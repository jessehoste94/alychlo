"""Fetch stock prices using yfinance."""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone

import yfinance as yf
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from database import Company, StockData, async_session

logger = logging.getLogger(__name__)


def get_all_stock_data(tickers: list[str]) -> dict:
    """Fetch stock data for multiple tickers in one batch request."""
    results = {}
    try:
        # Batch download - single API call for all tickers
        data = yf.download(tickers, period="2d", progress=False, group_by="ticker")

        if data.empty:
            logger.warning("yfinance returned empty data")
            return results

        for ticker in tickers:
            try:
                if len(tickers) == 1:
                    ticker_data = data
                else:
                    ticker_data = data[ticker]

                if ticker_data.empty or len(ticker_data) == 0:
                    continue

                latest = ticker_data.iloc[-1]
                price = latest.get("Close")
                if price is None or (hasattr(price, '__float__') and float(price) == 0):
                    continue

                prev_close = None
                if len(ticker_data) >= 2:
                    prev_close = ticker_data.iloc[-2].get("Close")

                change_pct = None
                if prev_close and float(prev_close) > 0:
                    change_pct = round(
                        ((float(price) - float(prev_close)) / float(prev_close)) * 100,
                        2,
                    )

                results[ticker] = {
                    "price": round(float(price), 2),
                    "change_pct": change_pct,
                    "volume": int(latest.get("Volume", 0)) if latest.get("Volume") else None,
                    "market_cap": None,  # not available from download
                }
            except Exception as e:
                logger.warning(f"Error processing {ticker}: {e}")

    except Exception as e:
        logger.warning(f"yfinance batch download error: {e}")

    return results


def get_historical_data(ticker: str, period: str = "3mo") -> list[dict]:
    """Fetch historical price data for a single ticker."""
    try:
        t = yf.Ticker(ticker)
        hist = t.history(period=period)
        if hist.empty:
            return []

        result = []
        for date, row in hist.iterrows():
            result.append({
                "date": date.strftime("%Y-%m-%d"),
                "close": round(float(row["Close"]), 2),
                "volume": int(row["Volume"]) if row.get("Volume") else None,
            })
        return result
    except Exception as e:
        logger.warning(f"Historical data error for {ticker}: {e}")
        return []


def get_earnings_data(ticker: str) -> dict | None:
    """Fetch earnings calendar data for a single ticker."""
    try:
        t = yf.Ticker(ticker)
        result = {
            "next_earnings_date": None,
            "last_earnings_date": None,
            "eps_estimate": None,
            "eps_actual": None,
        }

        # Try to get upcoming earnings from calendar
        try:
            cal = t.calendar
            if cal is not None:
                if isinstance(cal, dict):
                    ed = cal.get("Earnings Date")
                    if ed:
                        if isinstance(ed, list) and len(ed) > 0:
                            result["next_earnings_date"] = str(ed[0].date()) if hasattr(ed[0], 'date') else str(ed[0])
                        elif hasattr(ed, 'date'):
                            result["next_earnings_date"] = str(ed.date())
                    eps_est = cal.get("EPS Estimate")
                    if eps_est is not None:
                        result["eps_estimate"] = float(eps_est) if not (hasattr(eps_est, '__len__') and len(eps_est) == 0) else None
        except Exception:
            pass

        # Try to get historical earnings dates
        try:
            ed = t.earnings_dates
            if ed is not None and not ed.empty:
                # earnings_dates is a DataFrame with index as dates
                past = ed[ed.index <= datetime.now(timezone.utc)]
                if not past.empty:
                    last = past.iloc[0]
                    result["last_earnings_date"] = str(past.index[0].date())
                    if "EPS Estimate" in past.columns:
                        val = last.get("EPS Estimate")
                        if val is not None and str(val) != 'nan':
                            result["eps_estimate"] = result["eps_estimate"] or round(float(val), 2)
                    if "Reported EPS" in past.columns:
                        val = last.get("Reported EPS")
                        if val is not None and str(val) != 'nan':
                            result["eps_actual"] = round(float(val), 2)

                # Also check future dates for next earnings
                future = ed[ed.index > datetime.now(timezone.utc)]
                if not future.empty and not result["next_earnings_date"]:
                    result["next_earnings_date"] = str(future.index[-1].date())
        except Exception:
            pass

        # Only return if we have at least some data
        if result["next_earnings_date"] or result["last_earnings_date"]:
            return result
        return None
    except Exception as e:
        logger.warning(f"Earnings data error for {ticker}: {e}")
        return None


async def fetch_all_stocks():
    """Fetch stock data for all public companies."""
    async with async_session() as session:
        result = await session.execute(
            select(Company).where(Company.is_public == True)
        )
        companies = result.scalars().all()

        tickers = [c.ticker for c in companies if c.ticker]
        if not tickers:
            return 0

        # Run blocking yfinance call in thread
        loop = asyncio.get_event_loop()
        stock_data = await loop.run_in_executor(None, get_all_stock_data, tickers)

        updated = 0
        for company in companies:
            data = stock_data.get(company.ticker)
            if not data:
                continue

            stock = StockData(
                company_id=company.id,
                price=data["price"],
                change_pct=data["change_pct"],
                volume=data["volume"],
                market_cap=data["market_cap"],
            )
            session.add(stock)
            updated += 1

        await session.commit()
        logger.info(f"Updated stock data for {updated} companies")
        return updated
