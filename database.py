"""SQLAlchemy models and database initialization."""

import hashlib
from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    create_engine,
)
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import DeclarativeBase, relationship, sessionmaker

from config import DATABASE_URL


class Base(DeclarativeBase):
    pass


class Company(Base):
    __tablename__ = "companies"

    id = Column(Integer, primary_key=True)
    name = Column(String(200), nullable=False)
    ticker = Column(String(20), nullable=False, unique=True)
    exchange = Column(String(100))
    sector = Column(String(100))
    is_public = Column(Boolean, default=True)
    board_seat = Column(Boolean, default=False)
    search_terms = Column(Text)  # comma-separated
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    articles = relationship(
        "Article", secondary="article_companies", back_populates="companies"
    )
    stock_data = relationship("StockData", back_populates="company")


class Article(Base):
    __tablename__ = "articles"

    id = Column(Integer, primary_key=True)
    url = Column(Text, nullable=False)
    url_hash = Column(String(64), nullable=False, unique=True)
    title = Column(Text, nullable=False)
    source = Column(String(200))
    published_at = Column(DateTime)
    language = Column(String(10))
    snippet = Column(Text)
    fetched_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    companies = relationship(
        "Company", secondary="article_companies", back_populates="articles"
    )
    analysis = relationship("Analysis", back_populates="article", uselist=False)

    @staticmethod
    def hash_url(url: str) -> str:
        return hashlib.sha256(url.encode()).hexdigest()


class ArticleCompany(Base):
    __tablename__ = "article_companies"

    article_id = Column(Integer, ForeignKey("articles.id"), primary_key=True)
    company_id = Column(Integer, ForeignKey("companies.id"), primary_key=True)


class Analysis(Base):
    __tablename__ = "analysis"

    id = Column(Integer, primary_key=True)
    article_id = Column(Integer, ForeignKey("articles.id"), nullable=False)
    summary = Column(Text)
    sentiment = Column(Float)  # -1.0 to +1.0
    impact_score = Column(Integer)  # 1 to 5
    category = Column(String(100))  # earnings, regulatory, M&A, etc.
    is_alert = Column(Boolean, default=False)
    source_type = Column(String(50))  # press_release, news, opinion, research, blog
    is_ai_generated = Column(Boolean, default=False)
    analyzed_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    article = relationship("Article", back_populates="analysis")


class StockData(Base):
    __tablename__ = "stock_data"

    id = Column(Integer, primary_key=True)
    company_id = Column(Integer, ForeignKey("companies.id"), nullable=False)
    price = Column(Float)
    change_pct = Column(Float)
    volume = Column(Integer)
    market_cap = Column(Float)
    fetched_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    company = relationship("Company", back_populates="stock_data")


class Briefing(Base):
    __tablename__ = "briefings"

    id = Column(Integer, primary_key=True)
    content = Column(Text, nullable=False)
    date = Column(DateTime, nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


# Async engine and session
engine = create_async_engine(DATABASE_URL, echo=False)
async_session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


async def migrate_db():
    """Add new columns if they don't exist (safe to re-run)."""
    from sqlalchemy import text, inspect

    async with engine.begin() as conn:
        def _migrate(sync_conn):
            inspector = inspect(sync_conn)
            columns = [col["name"] for col in inspector.get_columns("analysis")]
            if "source_type" not in columns:
                sync_conn.execute(text("ALTER TABLE analysis ADD COLUMN source_type VARCHAR(50)"))
            if "is_ai_generated" not in columns:
                sync_conn.execute(text("ALTER TABLE analysis ADD COLUMN is_ai_generated BOOLEAN DEFAULT 0"))

        await conn.run_sync(_migrate)


async def init_db():
    """Create all tables and run migrations."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    await migrate_db()


async def get_session() -> AsyncSession:
    """Get a database session."""
    async with async_session() as session:
        yield session
