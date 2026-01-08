from datetime import datetime, date
from sqlalchemy import Column, Integer, String, Float, Text, DateTime, Date, Index, Boolean, ForeignKey, UniqueConstraint
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.database import Base


class DailySentiment(Base):
    """Daily aggregated sentiment data."""

    __tablename__ = "daily_sentiment"

    id = Column(Integer, primary_key=True, index=True)
    date = Column(Date, unique=True, nullable=False, index=True)
    bullish_pct = Column(Float, nullable=False)
    neutral_pct = Column(Float, nullable=False)
    bearish_pct = Column(Float, nullable=False)
    post_count = Column(Integer, nullable=False)
    avg_confidence = Column(Float, nullable=True)
    created_at = Column(DateTime, server_default=func.now())

    __table_args__ = (
        Index("idx_daily_sentiment_date_desc", date.desc()),
    )


class RedditPost(Base):
    """Raw Reddit posts for potential reanalysis."""

    __tablename__ = "reddit_posts"

    id = Column(Integer, primary_key=True, index=True)
    post_id = Column(String(20), unique=True, nullable=False, index=True)
    subreddit = Column(String(50), nullable=False, index=True)
    title = Column(Text, nullable=True)
    content = Column(Text, nullable=True)
    score = Column(Integer, nullable=True)  # Upvotes
    sentiment_label = Column(String(10), nullable=True)  # bullish/neutral/bearish
    sentiment_score = Column(Float, nullable=True)  # Confidence 0-1
    collected_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, server_default=func.now())

    __table_args__ = (
        Index("idx_reddit_posts_collected_desc", collected_at.desc()),
        Index("idx_reddit_posts_subreddit", subreddit),
    )


# ============================================================================
# NEW MODELS FOR TICKER-SPECIFIC LONG-TERM SENTIMENT TRACKING
# ============================================================================


class Ticker(Base):
    """S&P 500 tickers we're tracking."""

    __tablename__ = "tickers"

    id = Column(Integer, primary_key=True, index=True)
    symbol = Column(String(10), unique=True, nullable=False, index=True)  # e.g., "GOOGL"
    name = Column(String(100), nullable=True)  # e.g., "Alphabet Inc."
    sector = Column(String(50), nullable=True)  # e.g., "Technology"
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, server_default=func.now())

    # Relationships
    articles = relationship("Article", back_populates="ticker")
    weekly_sentiments = relationship("WeeklySentiment", back_populates="ticker")
    trend_changes = relationship("TrendChange", back_populates="ticker")


class Article(Base):
    """Individual news articles about a ticker."""

    __tablename__ = "articles"

    id = Column(Integer, primary_key=True, index=True)
    ticker_id = Column(Integer, ForeignKey("tickers.id"), nullable=False, index=True)
    source = Column(String(50), nullable=False)  # e.g., "yahoo", "seeking_alpha", "reuters"
    title = Column(Text, nullable=False)
    content = Column(Text, nullable=True)
    url = Column(Text, unique=True, nullable=False)
    published_at = Column(DateTime, nullable=True)
    sentiment_label = Column(String(10), nullable=True)  # bullish/neutral/bearish
    sentiment_score = Column(Float, nullable=True)  # Confidence 0-1
    collected_at = Column(DateTime, server_default=func.now())

    # Relationships
    ticker = relationship("Ticker", back_populates="articles")

    __table_args__ = (
        Index("idx_articles_ticker_published", ticker_id, published_at.desc()),
        Index("idx_articles_source", source),
    )


class WeeklySentiment(Base):
    """Weekly aggregated sentiment per ticker."""

    __tablename__ = "weekly_sentiment"

    id = Column(Integer, primary_key=True, index=True)
    ticker_id = Column(Integer, ForeignKey("tickers.id"), nullable=False, index=True)
    week_start = Column(Date, nullable=False)  # Monday of the week
    bullish_pct = Column(Float, nullable=False)
    neutral_pct = Column(Float, nullable=False)
    bearish_pct = Column(Float, nullable=False)
    article_count = Column(Integer, nullable=False)
    avg_confidence = Column(Float, nullable=True)
    trend_direction = Column(String(20), nullable=True)  # "improving", "declining", "stable"
    created_at = Column(DateTime, server_default=func.now())

    # Relationships
    ticker = relationship("Ticker", back_populates="weekly_sentiments")

    __table_args__ = (
        UniqueConstraint("ticker_id", "week_start", name="uq_ticker_week"),
        Index("idx_weekly_sentiment_ticker_week", ticker_id, week_start.desc()),
    )


class TrendChange(Base):
    """Detected sentiment trend changes (inflection points)."""

    __tablename__ = "trend_changes"

    id = Column(Integer, primary_key=True, index=True)
    ticker_id = Column(Integer, ForeignKey("tickers.id"), nullable=False, index=True)
    detected_at = Column(Date, nullable=False)
    from_sentiment = Column(String(10), nullable=False)  # e.g., "bearish"
    to_sentiment = Column(String(10), nullable=False)  # e.g., "bullish"
    confidence = Column(Float, nullable=True)
    summary = Column(Text, nullable=True)  # AI-generated summary of why the trend changed
    created_at = Column(DateTime, server_default=func.now())

    # Relationships
    ticker = relationship("Ticker", back_populates="trend_changes")

    __table_args__ = (
        Index("idx_trend_changes_ticker_date", ticker_id, detected_at.desc()),
    )
