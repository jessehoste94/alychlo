"""Fetch news from Google News RSS and Finnhub."""

from __future__ import annotations

import logging
import os
from datetime import datetime, timezone
from urllib.parse import quote

import feedparser
import finnhub
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from database import Article, ArticleCompany, Company, async_session

logger = logging.getLogger(__name__)


def _parse_date(entry) -> datetime | None:
    """Parse published date from RSS entry."""
    if hasattr(entry, "published_parsed") and entry.published_parsed:
        from calendar import timegm

        return datetime.fromtimestamp(timegm(entry.published_parsed), tz=timezone.utc)
    return None


async def fetch_google_news(company: Company, language: str = "en") -> list[dict]:
    """Fetch news for a company from Google News RSS."""
    search_terms = company.search_terms or company.name
    primary_term = search_terms.split(",")[0].strip()
    encoded = quote(primary_term)

    lang_params = {
        "en": "hl=en&gl=US&ceid=US:en",
        "nl": "hl=nl&gl=BE&ceid=BE:nl",
        "fr": "hl=fr&gl=BE&ceid=BE:fr",
    }
    params = lang_params.get(language, lang_params["en"])
    url = f"https://news.google.com/rss/search?q={encoded}&{params}"

    feed = feedparser.parse(url)
    articles = []

    for entry in feed.entries[:10]:  # max 10 per language per company
        article_url = entry.get("link", "")
        if not article_url:
            continue

        articles.append(
            {
                "url": article_url,
                "title": entry.get("title", ""),
                "source": entry.get("source", {}).get("title", "Unknown"),
                "published_at": _parse_date(entry),
                "language": language,
                "snippet": entry.get("summary", ""),
            }
        )

    return articles


def fetch_finnhub_news(ticker: str) -> list[dict]:
    """Fetch company news from Finnhub API."""
    api_key = os.getenv("FINNHUB_API_KEY")
    if not api_key:
        return []

    client = finnhub.Client(api_key=api_key)

    from datetime import timedelta

    now = datetime.now(timezone.utc)
    from_date = (now - timedelta(days=7)).strftime("%Y-%m-%d")
    to_date = now.strftime("%Y-%m-%d")

    # Finnhub uses base ticker without exchange suffix for some tickers
    base_ticker = ticker.split(".")[0] if "." in ticker else ticker

    try:
        news = client.company_news(base_ticker, _from=from_date, to=to_date)
    except Exception as e:
        logger.warning(f"Finnhub error for {ticker}: {e}")
        return []

    articles = []
    for item in news[:10]:
        url = item.get("url", "")
        if not url:
            continue
        articles.append(
            {
                "url": url,
                "title": item.get("headline", ""),
                "source": item.get("source", "Unknown"),
                "published_at": datetime.fromtimestamp(
                    item.get("datetime", 0), tz=timezone.utc
                ),
                "language": "en",
                "snippet": item.get("summary", ""),
            }
        )

    return articles


async def fetch_all_news():
    """Fetch news for all companies, deduplicate, and store in DB."""
    async with async_session() as session:
        result = await session.execute(select(Company))
        companies = result.scalars().all()

        total_new = 0

        for company in companies:
            raw_articles = []

            # Google News in all languages
            for lang in ["en", "nl", "fr"]:
                try:
                    articles = await fetch_google_news(company, lang)
                    raw_articles.extend(articles)
                except Exception as e:
                    logger.warning(
                        f"Google News error for {company.name} ({lang}): {e}"
                    )

            # Finnhub
            if company.is_public and company.ticker:
                try:
                    finnhub_articles = fetch_finnhub_news(company.ticker)
                    raw_articles.extend(finnhub_articles)
                except Exception as e:
                    logger.warning(f"Finnhub error for {company.name}: {e}")

            # Deduplicate and store
            for article_data in raw_articles:
                url_hash = Article.hash_url(article_data["url"])

                # Check if already exists
                existing = await session.execute(
                    select(Article).where(Article.url_hash == url_hash)
                )
                if existing.scalar_one_or_none():
                    # Link to this company if not already linked
                    existing_article = (
                        await session.execute(
                            select(Article).where(Article.url_hash == url_hash)
                        )
                    ).scalar_one()
                    link_exists = await session.execute(
                        select(ArticleCompany).where(
                            ArticleCompany.article_id == existing_article.id,
                            ArticleCompany.company_id == company.id,
                        )
                    )
                    if not link_exists.scalar_one_or_none():
                        session.add(
                            ArticleCompany(
                                article_id=existing_article.id,
                                company_id=company.id,
                            )
                        )
                    continue

                # New article
                article = Article(
                    url=article_data["url"],
                    url_hash=url_hash,
                    title=article_data["title"],
                    source=article_data["source"],
                    published_at=article_data["published_at"],
                    language=article_data["language"],
                    snippet=article_data["snippet"],
                )
                session.add(article)
                await session.flush()  # get the article.id

                session.add(
                    ArticleCompany(
                        article_id=article.id, company_id=company.id
                    )
                )
                total_new += 1

        await session.commit()
        logger.info(f"Fetched {total_new} new articles")
        return total_new
