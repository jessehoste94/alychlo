"""AI analysis using Claude API: article analysis, briefings, and chat."""

from __future__ import annotations

import json
import logging
import os
from datetime import datetime, timedelta, timezone

import asyncio
import anthropic
from sqlalchemy import select, desc, func
from sqlalchemy.ext.asyncio import AsyncSession

from config import AI_MODEL, MAX_ARTICLES_PER_BATCH
from database import (
    Analysis,
    Article,
    ArticleCompany,
    Briefing,
    Company,
    StockData,
    async_session,
)

logger = logging.getLogger(__name__)


def get_client():
    return anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))


async def analyze_articles():
    """Analyze unprocessed articles with Claude."""
    async with async_session() as session:
        # Find articles without analysis
        result = await session.execute(
            select(Article)
            .outerjoin(Analysis, Analysis.article_id == Article.id)
            .where(Analysis.id == None)
            .order_by(desc(Article.published_at))
            .limit(MAX_ARTICLES_PER_BATCH)
        )
        articles = result.scalars().all()

        if not articles:
            logger.info("No new articles to analyze")
            return 0

        client = get_client()
        analyzed = 0

        # Process in batch via a single prompt
        articles_text = []
        for a in articles:
            # Get linked companies
            company_result = await session.execute(
                select(Company)
                .join(ArticleCompany, ArticleCompany.company_id == Company.id)
                .where(ArticleCompany.article_id == a.id)
            )
            companies = company_result.scalars().all()
            company_names = ", ".join(c.name for c in companies)

            articles_text.append(
                f"ID: {a.id}\nTitle: {a.title}\nSource: {a.source}\nCompanies: {company_names}\nSnippet: {a.snippet or 'N/A'}"
            )

        prompt = f"""Analyze these news articles about portfolio companies. For each article, provide:
- summary: null (do not generate summaries)
- sentiment: float from -1.0 (very negative) to +1.0 (very positive)
- impact_score: integer 1-5 (1=routine, 5=major event like M&A, earnings shock, regulatory action)
- category: one of [earnings, regulatory, M&A, partnership, product, legal, market, management, other]
- is_alert: true if impact_score >= 4
- source_type: one of [press_release, news, opinion, research, blog]
- is_ai_generated: true if the article appears to be AI-generated clickbait or low-quality AI content

Return a JSON array with objects containing: article_id, summary, sentiment, impact_score, category, is_alert, source_type, is_ai_generated

Articles:
{chr(10).join(articles_text)}

Return ONLY valid JSON, no markdown formatting."""

        try:
            response = client.messages.create(
                model=AI_MODEL,
                max_tokens=4096,
                messages=[{"role": "user", "content": prompt}],
            )

            response_text = response.content[0].text.strip()
            # Remove markdown code fences if present
            if response_text.startswith("```"):
                response_text = response_text.split("\n", 1)[1]
                if response_text.endswith("```"):
                    response_text = response_text[:-3]

            analyses = json.loads(response_text)

            for item in analyses:
                analysis = Analysis(
                    article_id=item["article_id"],
                    summary=item.get("summary"),
                    sentiment=item.get("sentiment"),
                    impact_score=item.get("impact_score"),
                    category=item.get("category"),
                    is_alert=item.get("is_alert", False),
                    source_type=item.get("source_type"),
                    is_ai_generated=item.get("is_ai_generated", False),
                )
                session.add(analysis)
                analyzed += 1

            await session.commit()
            logger.info(f"Analyzed {analyzed} articles")

        except Exception as e:
            logger.error(f"AI analysis error: {e}")

        return analyzed


async def generate_briefing() -> dict | None:
    """Generate a daily executive briefing from recent news."""
    async with async_session() as session:
        # Get recent articles with analysis from past 24h
        since = datetime.now(timezone.utc) - timedelta(hours=24)
        result = await session.execute(
            select(Article, Analysis)
            .join(Analysis, Analysis.article_id == Article.id)
            .where(Article.fetched_at >= since)
            .order_by(desc(Analysis.impact_score))
            .limit(30)
        )
        rows = result.all()

        if not rows:
            return None

        # Get stock data
        stock_result = await session.execute(
            select(Company, StockData)
            .join(StockData, StockData.company_id == Company.id)
            .order_by(desc(StockData.fetched_at))
        )
        stock_rows = stock_result.all()

        # Build seen set for dedup
        seen_companies = set()
        stock_summary = []
        for company, stock in stock_rows:
            if company.id not in seen_companies:
                seen_companies.add(company.id)
                stock_summary.append(
                    f"- {company.name} ({company.ticker}): €{stock.price:.2f} ({'+' if (stock.change_pct or 0) >= 0 else ''}{stock.change_pct or 0:.2f}%)"
                )

        articles_summary = []
        for article, analysis in rows:
            articles_summary.append(
                f"- [{analysis.category}] {article.title} (sentiment: {analysis.sentiment}, impact: {analysis.impact_score}/5)\n  Summary: {analysis.summary}"
            )

        client = get_client()
        prompt = f"""You are the AI analyst for Alychlo, Marc Coucke's family office. Write a concise daily briefing for the investment team.

Today's date: {datetime.now().strftime('%A, %B %d, %Y')}

Stock prices:
{chr(10).join(stock_summary[:10])}

Recent news and analysis (sorted by impact):
{chr(10).join(articles_summary[:20])}

Write the briefing in this style:
1. Start with "Good morning, team." and a one-line market overview
2. "Key Developments" section with the 3-5 most important items
3. "Watchlist" section for items that need monitoring
4. Keep it concise and actionable - this is for busy executives
5. Use plain language, no jargon"""

        try:
            response = client.messages.create(
                model=AI_MODEL,
                max_tokens=2048,
                messages=[{"role": "user", "content": prompt}],
            )

            content = response.content[0].text

            briefing = Briefing(
                content=content, date=datetime.now(timezone.utc)
            )
            session.add(briefing)
            await session.commit()

            return {
                "content": content,
                "created_at": briefing.created_at.isoformat(),
            }

        except Exception as e:
            logger.error(f"Briefing generation error: {e}")
            return None


async def chat_response(message: str):
    """Generate a streaming chat response with portfolio context."""
    async with async_session() as session:
        # Gather context: companies, recent articles, stock data
        companies_result = await session.execute(select(Company))
        companies = companies_result.scalars().all()

        # Recent articles with analysis
        articles_result = await session.execute(
            select(Article, Analysis)
            .outerjoin(Analysis, Analysis.article_id == Article.id)
            .order_by(desc(Article.published_at))
            .limit(30)
        )
        recent_articles = articles_result.all()

        # Latest stock data
        stock_lines = []
        for c in companies:
            stock_result = await session.execute(
                select(StockData)
                .where(StockData.company_id == c.id)
                .order_by(desc(StockData.fetched_at))
                .limit(1)
            )
            stock = stock_result.scalar_one_or_none()
            if stock:
                stock_lines.append(
                    f"- {c.name} ({c.ticker}): €{stock.price:.2f}, change: {'+' if (stock.change_pct or 0) >= 0 else ''}{stock.change_pct or 0:.2f}%, volume: {stock.volume or 'N/A'}"
                )

        news_lines = []
        for article, analysis in recent_articles:
            line = f"- {article.title} (source: {article.source}, date: {article.published_at})"
            if analysis:
                line += f" [sentiment: {analysis.sentiment}, impact: {analysis.impact_score}/5, category: {analysis.category}]"
                if analysis.summary:
                    line += f"\n  AI Summary: {analysis.summary}"
            news_lines.append(line)

        company_list = ", ".join(f"{c.name} ({c.ticker})" for c in companies)

        system_prompt = f"""You are the AI analyst for Alychlo, Marc Coucke's family office investment platform. You have access to real-time portfolio data.

Portfolio companies: {company_list}

Current stock prices:
{chr(10).join(stock_lines) if stock_lines else 'No stock data available yet.'}

Recent news (last 30 articles):
{chr(10).join(news_lines) if news_lines else 'No news articles fetched yet.'}

Instructions:
- Answer questions about the portfolio using the data above
- Be concise and actionable
- If asked about something not in the data, say so honestly
- Use specific numbers and facts from the data"""

    client = anthropic.AsyncAnthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))

    async with client.messages.stream(
        model=AI_MODEL,
        max_tokens=2048,
        system=system_prompt,
        messages=[{"role": "user", "content": message}],
    ) as stream:
        async for text in stream.text_stream:
            yield text
