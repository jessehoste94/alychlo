"""Alychlo Intelligence Platform - FastAPI application."""

import json
import logging
from datetime import timezone
from typing import Optional
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy import select, func, desc

from config import PORTFOLIO_COMPANIES
from database import (
    init_db,
    async_session,
    Company,
    Article,
    ArticleCompany,
    Analysis,
    StockData,
    Briefing,
)
from news_fetcher import fetch_all_news
from stock_fetcher import fetch_all_stocks, get_historical_data, get_earnings_data
from ai_analyzer import analyze_articles, generate_briefing, chat_response
from scheduler import start_scheduler, stop_scheduler

from dotenv import load_dotenv

load_dotenv()

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


async def seed_companies():
    """Seed the database with initial portfolio companies."""
    async with async_session() as session:
        for company_data in PORTFOLIO_COMPANIES:
            existing = await session.execute(
                select(Company).where(Company.ticker == company_data["ticker"])
            )
            if existing.scalar_one_or_none():
                continue

            company = Company(
                name=company_data["name"],
                ticker=company_data["ticker"],
                exchange=company_data["exchange"],
                sector=company_data["sector"],
                is_public=company_data["is_public"],
                board_seat=company_data["board_seat"],
                search_terms=company_data["search_terms"],
            )
            session.add(company)

        await session.commit()
        logger.info("Seeded portfolio companies")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup and shutdown events."""
    await init_db()
    await seed_companies()
    logger.info("Database initialized and companies seeded")

    # Fetch initial data
    logger.info("Fetching initial news...")
    await fetch_all_news()
    logger.info("Fetching initial stock data...")
    await fetch_all_stocks()
    logger.info("Initial data fetch complete")

    # Start background scheduler
    start_scheduler()
    logger.info("Background scheduler started")

    yield

    stop_scheduler()


app = FastAPI(title="Alychlo Intelligence", lifespan=lifespan)

# Static files and templates
app.mount("/static", StaticFiles(directory="static"), name="static")
templates = Jinja2Templates(directory="templates")


def get_currency(exchange: str) -> str:
    """Return currency symbol based on exchange."""
    if exchange and "nasdaq" in exchange.lower():
        return "$"
    return "€"


# --- API Routes ---


@app.get("/api/companies")
async def api_companies():
    """List all portfolio companies with latest stock data."""
    async with async_session() as session:
        result = await session.execute(select(Company))
        companies = result.scalars().all()

        data = []
        for c in companies:
            # Latest stock data
            stock_result = await session.execute(
                select(StockData)
                .where(StockData.company_id == c.id)
                .order_by(desc(StockData.fetched_at))
                .limit(1)
            )
            stock = stock_result.scalar_one_or_none()

            # Article count
            count_result = await session.execute(
                select(func.count(ArticleCompany.article_id)).where(
                    ArticleCompany.company_id == c.id
                )
            )
            article_count = count_result.scalar() or 0

            # Latest sentiment
            sentiment_result = await session.execute(
                select(Analysis.sentiment)
                .join(Article, Analysis.article_id == Article.id)
                .join(ArticleCompany, ArticleCompany.article_id == Article.id)
                .where(ArticleCompany.company_id == c.id)
                .order_by(desc(Analysis.analyzed_at))
                .limit(5)
            )
            sentiments = [s for (s,) in sentiment_result.all() if s is not None]
            avg_sentiment = (
                round(sum(sentiments) / len(sentiments), 2) if sentiments else None
            )

            # Alert count
            alert_result = await session.execute(
                select(func.count(Analysis.id))
                .join(Article, Analysis.article_id == Article.id)
                .join(ArticleCompany, ArticleCompany.article_id == Article.id)
                .where(ArticleCompany.company_id == c.id, Analysis.is_alert == True)
            )
            alert_count = alert_result.scalar() or 0

            data.append(
                {
                    "id": c.id,
                    "name": c.name,
                    "ticker": c.ticker,
                    "exchange": c.exchange,
                    "sector": c.sector,
                    "is_public": c.is_public,
                    "board_seat": c.board_seat,
                    "currency": get_currency(c.exchange),
                    "price": stock.price if stock else None,
                    "change_pct": stock.change_pct if stock else None,
                    "volume": stock.volume if stock else None,
                    "market_cap": stock.market_cap if stock else None,
                    "article_count": article_count,
                    "avg_sentiment": avg_sentiment,
                    "alert_count": alert_count,
                }
            )

        return data


@app.get("/api/timeline")
async def api_timeline(
    limit: int = 30,
    offset: int = 0,
    company_id: Optional[int] = None,
    since: Optional[str] = None,
):
    """Timeline feed of articles with analysis, ordered by recency."""
    async with async_session() as session:
        query = (
            select(Article)
            .outerjoin(Analysis, Analysis.article_id == Article.id)
            .order_by(desc(Article.published_at))
        )

        if company_id:
            query = query.join(
                ArticleCompany, ArticleCompany.article_id == Article.id
            ).where(ArticleCompany.company_id == company_id)

        if since:
            from datetime import datetime as dt
            try:
                since_dt = dt.fromisoformat(since)
                query = query.where(Article.published_at >= since_dt)
            except ValueError:
                pass

        query = query.offset(offset).limit(limit)
        result = await session.execute(query)
        articles = result.scalars().unique().all()

        data = []
        for a in articles:
            analysis_result = await session.execute(
                select(Analysis).where(Analysis.article_id == a.id)
            )
            analysis = analysis_result.scalar_one_or_none()

            company_result = await session.execute(
                select(Company)
                .join(ArticleCompany, ArticleCompany.company_id == Company.id)
                .where(ArticleCompany.article_id == a.id)
            )
            companies = company_result.scalars().all()

            data.append(
                {
                    "id": a.id,
                    "url": a.url,
                    "title": a.title,
                    "source": a.source,
                    "published_at": (
                        a.published_at.isoformat() if a.published_at else None
                    ),
                    "language": a.language,
                    "snippet": a.snippet,
                    "companies": [
                        {"id": c.id, "name": c.name, "ticker": c.ticker}
                        for c in companies
                    ],
                    "analysis": (
                        {
                            "sentiment": analysis.sentiment,
                            "impact_score": analysis.impact_score,
                            "category": analysis.category,
                            "is_alert": analysis.is_alert,
                            "source_type": analysis.source_type,
                            "is_ai_generated": analysis.is_ai_generated,
                        }
                        if analysis
                        else None
                    ),
                }
            )

        return data


@app.get("/api/search")
async def api_search(q: str = "", limit: int = 30):
    """Search articles by title and snippet."""
    if not q or len(q.strip()) < 2:
        return []

    search_term = f"%{q.strip()}%"
    async with async_session() as session:
        query = (
            select(Article)
            .outerjoin(Analysis, Analysis.article_id == Article.id)
            .where((Article.title.ilike(search_term)) | (Article.snippet.ilike(search_term)))
            .order_by(desc(Article.published_at))
            .limit(limit)
        )
        result = await session.execute(query)
        articles = result.scalars().unique().all()

        data = []
        for a in articles:
            analysis_result = await session.execute(
                select(Analysis).where(Analysis.article_id == a.id)
            )
            analysis = analysis_result.scalar_one_or_none()

            company_result = await session.execute(
                select(Company)
                .join(ArticleCompany, ArticleCompany.company_id == Company.id)
                .where(ArticleCompany.article_id == a.id)
            )
            companies = company_result.scalars().all()

            data.append(
                {
                    "id": a.id,
                    "url": a.url,
                    "title": a.title,
                    "source": a.source,
                    "published_at": (
                        a.published_at.isoformat() if a.published_at else None
                    ),
                    "language": a.language,
                    "snippet": a.snippet,
                    "companies": [
                        {"id": c.id, "name": c.name, "ticker": c.ticker}
                        for c in companies
                    ],
                    "analysis": (
                        {
                            "sentiment": analysis.sentiment,
                            "impact_score": analysis.impact_score,
                            "category": analysis.category,
                            "is_alert": analysis.is_alert,
                            "source_type": analysis.source_type,
                            "is_ai_generated": analysis.is_ai_generated,
                        }
                        if analysis
                        else None
                    ),
                }
            )

        return data


@app.get("/api/news")
async def api_news(company_id: Optional[int] = None, alerts_only: bool = False):
    """List articles, optionally filtered by company or alerts."""
    async with async_session() as session:
        query = (
            select(Article)
            .outerjoin(Analysis, Analysis.article_id == Article.id)
            .order_by(desc(Article.published_at))
        )

        if company_id:
            query = query.join(
                ArticleCompany, ArticleCompany.article_id == Article.id
            ).where(ArticleCompany.company_id == company_id)

        if alerts_only:
            query = query.where(Analysis.is_alert == True)

        query = query.limit(100)
        result = await session.execute(query)
        articles = result.scalars().unique().all()

        data = []
        for a in articles:
            # Get analysis if exists
            analysis_result = await session.execute(
                select(Analysis).where(Analysis.article_id == a.id)
            )
            analysis = analysis_result.scalar_one_or_none()

            # Get linked companies
            company_result = await session.execute(
                select(Company)
                .join(ArticleCompany, ArticleCompany.company_id == Company.id)
                .where(ArticleCompany.article_id == a.id)
            )
            companies = company_result.scalars().all()

            data.append(
                {
                    "id": a.id,
                    "url": a.url,
                    "title": a.title,
                    "source": a.source,
                    "published_at": (
                        a.published_at.isoformat() if a.published_at else None
                    ),
                    "language": a.language,
                    "snippet": a.snippet,
                    "companies": [
                        {"id": c.id, "name": c.name, "ticker": c.ticker}
                        for c in companies
                    ],
                    "analysis": (
                        {
                            "summary": analysis.summary,
                            "sentiment": analysis.sentiment,
                            "impact_score": analysis.impact_score,
                            "category": analysis.category,
                            "is_alert": analysis.is_alert,
                            "source_type": analysis.source_type,
                            "is_ai_generated": analysis.is_ai_generated,
                        }
                        if analysis
                        else None
                    ),
                }
            )

        return data


@app.get("/api/sentiment/history/{company_id}")
async def api_sentiment_history(company_id: int, period: str = "3mo"):
    """Get sentiment history for a company, aggregated by date."""
    from datetime import datetime as dt, timedelta

    period_days = {"1mo": 30, "3mo": 90, "6mo": 180, "1y": 365}
    days = period_days.get(period, 90)
    since = dt.now(timezone.utc) - timedelta(days=days)

    async with async_session() as session:
        result = await session.execute(
            select(
                func.date(Article.published_at).label("date"),
                func.avg(Analysis.sentiment).label("avg_sentiment"),
                func.count(Analysis.id).label("article_count"),
            )
            .join(Analysis, Analysis.article_id == Article.id)
            .join(ArticleCompany, ArticleCompany.article_id == Article.id)
            .where(
                ArticleCompany.company_id == company_id,
                Article.published_at >= since,
                Analysis.sentiment.isnot(None),
            )
            .group_by(func.date(Article.published_at))
            .order_by(func.date(Article.published_at))
        )
        rows = result.all()

        return [
            {
                "date": str(row.date),
                "avg_sentiment": round(float(row.avg_sentiment), 3),
                "article_count": row.article_count,
            }
            for row in rows
        ]


@app.get("/api/stocks")
async def api_stocks():
    """Get latest stock data for all companies."""
    async with async_session() as session:
        result = await session.execute(
            select(Company).where(Company.is_public == True)
        )
        companies = result.scalars().all()

        data = []
        for c in companies:
            stock_result = await session.execute(
                select(StockData)
                .where(StockData.company_id == c.id)
                .order_by(desc(StockData.fetched_at))
                .limit(1)
            )
            stock = stock_result.scalar_one_or_none()
            if stock:
                data.append(
                    {
                        "company": c.name,
                        "ticker": c.ticker,
                        "price": stock.price,
                        "change_pct": stock.change_pct,
                        "volume": stock.volume,
                        "market_cap": stock.market_cap,
                        "fetched_at": stock.fetched_at.isoformat(),
                    }
                )

        return data


@app.get("/api/stocks/history/{company_id}")
async def api_stock_history(company_id: int, period: str = "3mo"):
    """Get historical price data for a company."""
    import asyncio

    valid_periods = {"1mo", "3mo", "6mo", "1y"}
    if period not in valid_periods:
        period = "3mo"

    async with async_session() as session:
        result = await session.execute(
            select(Company).where(Company.id == company_id)
        )
        company = result.scalar_one_or_none()
        if not company or not company.ticker:
            return JSONResponse(status_code=404, content={"error": "Company not found"})

        loop = asyncio.get_event_loop()
        history = await loop.run_in_executor(
            None, get_historical_data, company.ticker, period
        )

        return {
            "ticker": company.ticker,
            "currency": get_currency(company.exchange),
            "period": period,
            "data": history,
        }


@app.get("/api/earnings")
async def api_earnings():
    """Get earnings calendar data for all public companies."""
    import asyncio

    async with async_session() as session:
        result = await session.execute(
            select(Company).where(Company.is_public == True)
        )
        companies = result.scalars().all()

        loop = asyncio.get_event_loop()
        data = []
        for c in companies:
            earnings = await loop.run_in_executor(None, get_earnings_data, c.ticker)
            data.append({
                "company_id": c.id,
                "name": c.name,
                "ticker": c.ticker,
                "currency": get_currency(c.exchange),
                "next_earnings_date": earnings["next_earnings_date"] if earnings else None,
                "last_earnings_date": earnings["last_earnings_date"] if earnings else None,
                "eps_estimate": earnings["eps_estimate"] if earnings else None,
                "eps_actual": earnings["eps_actual"] if earnings else None,
            })

        # Sort by next earnings date (companies with dates first, then by date)
        data.sort(key=lambda x: (x["next_earnings_date"] is None, x["next_earnings_date"] or ""))
        return data


@app.post("/api/fetch-news")
async def trigger_news_fetch():
    """Manually trigger news fetch."""
    count = await fetch_all_news()
    return {"new_articles": count}


@app.post("/api/fetch-stocks")
async def trigger_stock_fetch():
    """Manually trigger stock data fetch."""
    count = await fetch_all_stocks()
    return {"updated": count}


@app.post("/api/analyze")
async def trigger_analysis():
    """Manually trigger AI analysis of unprocessed articles."""
    count = await analyze_articles()
    return {"analyzed": count}


@app.get("/api/briefing")
async def api_get_briefing():
    """Get the latest briefing."""
    async with async_session() as session:
        result = await session.execute(
            select(Briefing).order_by(desc(Briefing.created_at)).limit(1)
        )
        briefing = result.scalar_one_or_none()
        if not briefing:
            return {"content": None}
        return {
            "content": briefing.content,
            "created_at": briefing.created_at.isoformat(),
        }


@app.post("/api/generate-briefing")
async def trigger_briefing():
    """Generate a new daily briefing."""
    result = await generate_briefing()
    if not result:
        return JSONResponse(
            status_code=500, content={"error": "Failed to generate briefing"}
        )
    return result


@app.post("/api/chat")
async def api_chat(request: Request):
    """Chat with AI about the portfolio. Returns SSE stream."""
    body = await request.json()
    message = body.get("message", "")

    if not message:
        return JSONResponse(status_code=400, content={"error": "No message provided"})

    async def event_stream():
        try:
            async for text in chat_response(message):
                yield f"data: {json.dumps({'text': text})}\n\n"
            yield "data: [DONE]\n\n"
        except Exception as e:
            yield f"data: {json.dumps({'error': str(e)})}\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream")


@app.get("/api/last-refresh")
async def api_last_refresh():
    """Get timestamps of last news and stock fetch."""
    async with async_session() as session:
        news_result = await session.execute(
            select(Article.fetched_at).order_by(desc(Article.fetched_at)).limit(1)
        )
        last_news = news_result.scalar_one_or_none()

        stock_result = await session.execute(
            select(StockData.fetched_at).order_by(desc(StockData.fetched_at)).limit(1)
        )
        last_stock = stock_result.scalar_one_or_none()

        return {
            "last_news": last_news.isoformat() if last_news else None,
            "last_stock": last_stock.isoformat() if last_stock else None,
        }


@app.get("/api/alert-count")
async def api_alert_count():
    """Get total unread alert count."""
    async with async_session() as session:
        result = await session.execute(
            select(func.count(Analysis.id)).where(Analysis.is_alert == True)
        )
        count = result.scalar() or 0
        return {"count": count}


# --- Page Routes ---


@app.get("/")
async def timeline_page(request: Request):
    return templates.TemplateResponse("timeline.html", {"request": request})


@app.get("/portfolio")
async def portfolio_page(request: Request):
    return templates.TemplateResponse("dashboard.html", {"request": request})


@app.get("/company/{company_id}")
async def company_detail(request: Request, company_id: int):
    return templates.TemplateResponse(
        "company.html", {"request": request, "company_id": company_id}
    )


@app.get("/alerts")
async def alerts_page(request: Request):
    return templates.TemplateResponse("alerts.html", {"request": request})


@app.get("/earnings")
async def earnings_page(request: Request):
    return templates.TemplateResponse("earnings.html", {"request": request})


@app.get("/briefing")
async def briefing_page(request: Request):
    return templates.TemplateResponse("briefing.html", {"request": request})


@app.get("/chat")
async def chat_page(request: Request):
    return templates.TemplateResponse("chat.html", {"request": request})


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app:app", host="0.0.0.0", port=8000, reload=True)
