"""
News Collection Script

Run this script to test news scraping and database storage.
Usage: python -m scripts.collect_news [--mock] [--ticker SYMBOL]

Options:
    --mock      Use mock data instead of real scraping
    --ticker    Only collect for specific ticker (default: all)
"""

import asyncio
import argparse
import sys
from pathlib import Path

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker

from app.config import get_settings
from app.models import Ticker
from app.services.news_scraper_service import (
    get_news_aggregator,
    get_mock_articles,
)
from app.services.ticker_service import TickerService


async def collect_news(use_mock: bool = False, ticker_symbol: str = None):
    """Collect news for all active tickers or a specific one."""
    settings = get_settings()

    engine = create_async_engine(settings.database_url, echo=False)
    async_session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async with async_session() as session:
        ticker_service = TickerService(session)

        print("=" * 70)
        print("News Collection")
        print("=" * 70)

        # Get tickers to process
        if ticker_symbol:
            ticker = await ticker_service.get_ticker_by_symbol(ticker_symbol)
            if not ticker:
                print(f"Error: Ticker '{ticker_symbol}' not found in database.")
                print("Run 'python -m scripts.seed_tickers' first to populate tickers.")
                return
            tickers = [ticker]
        else:
            tickers = await ticker_service.get_all_active_tickers()

        if not tickers:
            print("No active tickers found. Run 'python -m scripts.seed_tickers' first.")
            return

        print(f"Mode: {'MOCK DATA' if use_mock else 'LIVE SCRAPING'}")
        print(f"Tickers to process: {len(tickers)}")
        print("-" * 70)

        total_inserted = 0
        total_skipped = 0

        for ticker in tickers:
            print(f"\n[{ticker.symbol}] {ticker.name}")
            print(f"  Sector: {ticker.sector}")

            if use_mock:
                # Use mock data
                articles = get_mock_articles(ticker.symbol, count=10)
                print(f"  Generated {len(articles)} mock articles")
            else:
                # Real scraping
                print("  Fetching from news sources...")
                aggregator = get_news_aggregator()
                articles = await aggregator.fetch_all_sources(
                    ticker=ticker.symbol,
                    company_name=ticker.name,
                )
                print(f"  Scraped {len(articles)} articles")

            if articles:
                # Show sample articles
                print(f"  Sample headlines:")
                for article in articles[:3]:
                    print(f"    - [{article.source}] {article.title[:60]}...")

                # Save to database
                inserted, skipped = await ticker_service.save_articles_batch(
                    articles, ticker.id
                )
                print(f"  Database: {inserted} new, {skipped} duplicates")
                total_inserted += inserted
                total_skipped += skipped
            else:
                print("  No articles found")

            # Small delay between tickers to be polite to servers
            if not use_mock and ticker != tickers[-1]:
                await asyncio.sleep(1)

        # Summary
        print("\n" + "=" * 70)
        print("Summary")
        print("=" * 70)
        print(f"Tickers processed: {len(tickers)}")
        print(f"Articles inserted: {total_inserted}")
        print(f"Duplicates skipped: {total_skipped}")

        # Show database stats
        print("\nDatabase Statistics:")
        for ticker in tickers:
            stats = await ticker_service.get_ticker_stats(ticker.id)
            sources = ", ".join(
                f"{k}: {v}" for k, v in stats["by_source"].items()
            ) or "none"
            print(
                f"  {ticker.symbol}: {stats['total_articles']} articles "
                f"({stats['analyzed_articles']} analyzed) [{sources}]"
            )

    await engine.dispose()
    print("\nDone!")


def main():
    parser = argparse.ArgumentParser(description="Collect news articles for tickers")
    parser.add_argument(
        "--mock",
        action="store_true",
        help="Use mock data instead of real scraping",
    )
    parser.add_argument(
        "--ticker",
        type=str,
        help="Only collect for specific ticker symbol (e.g., GOOGL)",
    )
    args = parser.parse_args()

    asyncio.run(collect_news(use_mock=args.mock, ticker_symbol=args.ticker))


if __name__ == "__main__":
    main()