"""
Ticker Service

Handles all database operations for tickers, articles, and sentiment data.
"""

import logging
from datetime import datetime, date, timedelta
from typing import Optional

from sqlalchemy import select, func, and_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.dialects.postgresql import insert

from app.models import Ticker, Article, WeeklySentiment, TrendChange
from app.services.news_scraper_service import NewsArticle

logger = logging.getLogger(__name__)


class TickerService:
    """Service for ticker-related database operations."""

    def __init__(self, session: AsyncSession):
        self.session = session

    # =========================================================================
    # Ticker Operations
    # =========================================================================

    async def get_all_active_tickers(self) -> list[Ticker]:
        """Get all active tickers from the database."""
        result = await self.session.execute(
            select(Ticker).where(Ticker.is_active == True).order_by(Ticker.symbol)
        )
        return list(result.scalars().all())

    async def get_ticker_by_symbol(self, symbol: str) -> Optional[Ticker]:
        """Get a ticker by its symbol."""
        result = await self.session.execute(
            select(Ticker).where(Ticker.symbol == symbol.upper())
        )
        return result.scalar_one_or_none()

    async def get_ticker_by_id(self, ticker_id: int) -> Optional[Ticker]:
        """Get a ticker by its ID."""
        result = await self.session.execute(
            select(Ticker).where(Ticker.id == ticker_id)
        )
        return result.scalar_one_or_none()

    # =========================================================================
    # Article Operations
    # =========================================================================

    async def save_article(self, article: NewsArticle, ticker_id: int) -> Optional[Article]:
        """
        Save an article to the database.

        Uses INSERT ... ON CONFLICT DO NOTHING to handle duplicates.

        Args:
            article: NewsArticle from scraper
            ticker_id: Database ID of the ticker

        Returns:
            Article if inserted, None if duplicate
        """
        try:
            stmt = insert(Article).values(
                ticker_id=ticker_id,
                source=article.source,
                title=article.title,
                content=article.content,
                url=article.url,
                published_at=article.published_at,
            ).on_conflict_do_nothing(index_elements=["url"])

            result = await self.session.execute(stmt)
            await self.session.commit()

            if result.rowcount > 0:
                # Fetch the inserted article
                db_result = await self.session.execute(
                    select(Article).where(Article.url == article.url)
                )
                return db_result.scalar_one_or_none()

            return None

        except Exception as e:
            logger.error(f"Error saving article: {e}")
            await self.session.rollback()
            return None

    async def save_articles_batch(
        self, articles: list[NewsArticle], ticker_id: int
    ) -> tuple[int, int]:
        """
        Save multiple articles in batch.

        Args:
            articles: List of NewsArticle objects
            ticker_id: Database ID of the ticker

        Returns:
            Tuple of (inserted_count, skipped_count)
        """
        inserted = 0
        skipped = 0

        for article in articles:
            result = await self.save_article(article, ticker_id)
            if result:
                inserted += 1
            else:
                skipped += 1

        logger.info(
            f"Batch save: {inserted} inserted, {skipped} skipped for ticker_id={ticker_id}"
        )
        return inserted, skipped

    async def get_articles_for_ticker(
        self,
        ticker_id: int,
        limit: int = 50,
        since: Optional[datetime] = None,
        source: Optional[str] = None,
    ) -> list[Article]:
        """
        Get articles for a ticker with optional filters.

        Args:
            ticker_id: Database ID of the ticker
            limit: Maximum number of articles to return
            since: Only return articles collected after this datetime
            source: Filter by source (yahoo, seeking_alpha, reuters)

        Returns:
            List of Article objects
        """
        query = select(Article).where(Article.ticker_id == ticker_id)

        if since:
            query = query.where(Article.collected_at >= since)

        if source:
            query = query.where(Article.source == source)

        query = query.order_by(Article.collected_at.desc()).limit(limit)

        result = await self.session.execute(query)
        return list(result.scalars().all())

    async def get_unanalyzed_articles(
        self, ticker_id: int, limit: int = 100
    ) -> list[Article]:
        """Get articles that haven't been analyzed for sentiment yet."""
        result = await self.session.execute(
            select(Article)
            .where(
                and_(
                    Article.ticker_id == ticker_id,
                    Article.sentiment_label == None,
                )
            )
            .order_by(Article.collected_at.desc())
            .limit(limit)
        )
        return list(result.scalars().all())

    async def update_article_sentiment(
        self, article_id: int, label: str, score: float
    ) -> bool:
        """
        Update sentiment for an article.

        Args:
            article_id: Database ID of the article
            label: Sentiment label (bullish/neutral/bearish)
            score: Confidence score (0-1)

        Returns:
            True if updated, False otherwise
        """
        try:
            result = await self.session.execute(
                select(Article).where(Article.id == article_id)
            )
            article = result.scalar_one_or_none()

            if article:
                article.sentiment_label = label
                article.sentiment_score = score
                await self.session.commit()
                return True

            return False

        except Exception as e:
            logger.error(f"Error updating article sentiment: {e}")
            await self.session.rollback()
            return False

    # =========================================================================
    # Weekly Sentiment Operations
    # =========================================================================

    async def get_week_start(self, d: date) -> date:
        """Get the Monday of the week containing the given date."""
        return d - timedelta(days=d.weekday())

    async def calculate_weekly_sentiment(
        self, ticker_id: int, week_start: date
    ) -> Optional[dict]:
        """
        Calculate weekly sentiment aggregation from articles.

        Args:
            ticker_id: Database ID of the ticker
            week_start: Monday of the week to calculate

        Returns:
            Dict with sentiment percentages, or None if no articles
        """
        week_end = week_start + timedelta(days=7)

        # Get all analyzed articles for the week
        result = await self.session.execute(
            select(Article).where(
                and_(
                    Article.ticker_id == ticker_id,
                    Article.sentiment_label != None,
                    Article.published_at >= week_start,
                    Article.published_at < week_end,
                )
            )
        )
        articles = list(result.scalars().all())

        if not articles:
            return None

        # Count sentiments
        counts = {"bullish": 0, "neutral": 0, "bearish": 0}
        total_confidence = 0.0

        for article in articles:
            label = article.sentiment_label.lower()
            if label in counts:
                counts[label] += 1
            if article.sentiment_score:
                total_confidence += article.sentiment_score

        total = len(articles)

        return {
            "bullish_pct": (counts["bullish"] / total) * 100,
            "neutral_pct": (counts["neutral"] / total) * 100,
            "bearish_pct": (counts["bearish"] / total) * 100,
            "article_count": total,
            "avg_confidence": total_confidence / total if total > 0 else None,
        }

    async def save_weekly_sentiment(
        self,
        ticker_id: int,
        week_start: date,
        bullish_pct: float,
        neutral_pct: float,
        bearish_pct: float,
        article_count: int,
        avg_confidence: Optional[float] = None,
        trend_direction: Optional[str] = None,
    ) -> WeeklySentiment:
        """Save or update weekly sentiment data."""
        # Check if exists
        result = await self.session.execute(
            select(WeeklySentiment).where(
                and_(
                    WeeklySentiment.ticker_id == ticker_id,
                    WeeklySentiment.week_start == week_start,
                )
            )
        )
        existing = result.scalar_one_or_none()

        if existing:
            existing.bullish_pct = bullish_pct
            existing.neutral_pct = neutral_pct
            existing.bearish_pct = bearish_pct
            existing.article_count = article_count
            existing.avg_confidence = avg_confidence
            existing.trend_direction = trend_direction
            await self.session.commit()
            return existing
        else:
            weekly = WeeklySentiment(
                ticker_id=ticker_id,
                week_start=week_start,
                bullish_pct=bullish_pct,
                neutral_pct=neutral_pct,
                bearish_pct=bearish_pct,
                article_count=article_count,
                avg_confidence=avg_confidence,
                trend_direction=trend_direction,
            )
            self.session.add(weekly)
            await self.session.commit()
            return weekly

    async def get_weekly_sentiment_history(
        self, ticker_id: int, weeks: int = 12
    ) -> list[WeeklySentiment]:
        """Get weekly sentiment history for a ticker."""
        result = await self.session.execute(
            select(WeeklySentiment)
            .where(WeeklySentiment.ticker_id == ticker_id)
            .order_by(WeeklySentiment.week_start.desc())
            .limit(weeks)
        )
        return list(result.scalars().all())

    # =========================================================================
    # Trend Change Operations
    # =========================================================================

    async def save_trend_change(
        self,
        ticker_id: int,
        detected_at: date,
        from_sentiment: str,
        to_sentiment: str,
        confidence: Optional[float] = None,
        summary: Optional[str] = None,
    ) -> TrendChange:
        """Save a detected trend change."""
        trend_change = TrendChange(
            ticker_id=ticker_id,
            detected_at=detected_at,
            from_sentiment=from_sentiment,
            to_sentiment=to_sentiment,
            confidence=confidence,
            summary=summary,
        )
        self.session.add(trend_change)
        await self.session.commit()
        return trend_change

    async def get_recent_trend_changes(
        self, ticker_id: int, limit: int = 5
    ) -> list[TrendChange]:
        """Get recent trend changes for a ticker."""
        result = await self.session.execute(
            select(TrendChange)
            .where(TrendChange.ticker_id == ticker_id)
            .order_by(TrendChange.detected_at.desc())
            .limit(limit)
        )
        return list(result.scalars().all())

    # =========================================================================
    # Stats & Summary
    # =========================================================================

    async def get_ticker_stats(self, ticker_id: int) -> dict:
        """Get statistics for a ticker."""
        # Total articles
        article_count = await self.session.execute(
            select(func.count(Article.id)).where(Article.ticker_id == ticker_id)
        )

        # Articles by source
        source_counts = await self.session.execute(
            select(Article.source, func.count(Article.id))
            .where(Article.ticker_id == ticker_id)
            .group_by(Article.source)
        )

        # Analyzed articles
        analyzed_count = await self.session.execute(
            select(func.count(Article.id)).where(
                and_(
                    Article.ticker_id == ticker_id,
                    Article.sentiment_label != None,
                )
            )
        )

        return {
            "total_articles": article_count.scalar() or 0,
            "analyzed_articles": analyzed_count.scalar() or 0,
            "by_source": dict(source_counts.all()),
        }