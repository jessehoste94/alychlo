"""Background job scheduler for automatic data fetching."""

import asyncio
import logging

from apscheduler.schedulers.asyncio import AsyncIOScheduler

from config import NEWS_FETCH_INTERVAL_MINUTES, STOCK_FETCH_INTERVAL_MINUTES
from news_fetcher import fetch_all_news
from stock_fetcher import fetch_all_stocks
from ai_analyzer import analyze_articles

logger = logging.getLogger(__name__)

scheduler = AsyncIOScheduler()


async def news_job():
    """Fetch news and analyze new articles."""
    try:
        new_count = await fetch_all_news()
        if new_count > 0:
            await analyze_articles()
        logger.info(f"News job complete: {new_count} new articles")
    except Exception as e:
        logger.error(f"News job failed: {e}")


async def stock_job():
    """Fetch latest stock prices."""
    try:
        updated = await fetch_all_stocks()
        logger.info(f"Stock job complete: {updated} updated")
    except Exception as e:
        logger.error(f"Stock job failed: {e}")


def start_scheduler():
    """Start the background scheduler."""
    scheduler.add_job(
        news_job,
        "interval",
        minutes=NEWS_FETCH_INTERVAL_MINUTES,
        id="news_fetch",
        replace_existing=True,
    )
    scheduler.add_job(
        stock_job,
        "interval",
        minutes=STOCK_FETCH_INTERVAL_MINUTES,
        id="stock_fetch",
        replace_existing=True,
    )
    scheduler.start()
    logger.info(
        f"Scheduler started: news every {NEWS_FETCH_INTERVAL_MINUTES}min, stocks every {STOCK_FETCH_INTERVAL_MINUTES}min"
    )


def stop_scheduler():
    """Stop the background scheduler."""
    scheduler.shutdown()
