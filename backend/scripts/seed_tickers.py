"""
Seed Database with Top 10 S&P 500 Tickers

Run this script to populate the tickers table with initial data.
Usage: python -m scripts.seed_tickers
"""

import asyncio
import sys
from pathlib import Path

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker

from app.config import get_settings
from app.models import Ticker

# Top 10 S&P 500 by market cap (as of late 2024)
TOP_10_TICKERS = [
    {"symbol": "AAPL", "name": "Apple Inc.", "sector": "Technology"},
    {"symbol": "MSFT", "name": "Microsoft Corporation", "sector": "Technology"},
    {"symbol": "GOOGL", "name": "Alphabet Inc.", "sector": "Technology"},
    {"symbol": "AMZN", "name": "Amazon.com Inc.", "sector": "Consumer Discretionary"},
    {"symbol": "NVDA", "name": "NVIDIA Corporation", "sector": "Technology"},
    {"symbol": "META", "name": "Meta Platforms Inc.", "sector": "Technology"},
    {"symbol": "TSLA", "name": "Tesla Inc.", "sector": "Consumer Discretionary"},
    {"symbol": "BRK.B", "name": "Berkshire Hathaway Inc.", "sector": "Financials"},
    {"symbol": "JPM", "name": "JPMorgan Chase & Co.", "sector": "Financials"},
    {"symbol": "V", "name": "Visa Inc.", "sector": "Financials"},
]


async def seed_tickers():
    """Seed the database with top 10 S&P 500 tickers."""
    settings = get_settings()

    engine = create_async_engine(settings.database_url, echo=False)
    async_session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async with async_session() as session:
        print("=" * 60)
        print("Seeding Tickers Table")
        print("=" * 60)

        added = 0
        skipped = 0

        for ticker_data in TOP_10_TICKERS:
            # Check if ticker already exists
            result = await session.execute(
                select(Ticker).where(Ticker.symbol == ticker_data["symbol"])
            )
            existing = result.scalar_one_or_none()

            if existing:
                print(f"  [SKIP] {ticker_data['symbol']} - already exists")
                skipped += 1
            else:
                ticker = Ticker(
                    symbol=ticker_data["symbol"],
                    name=ticker_data["name"],
                    sector=ticker_data["sector"],
                    is_active=True,
                )
                session.add(ticker)
                print(f"  [ADD]  {ticker_data['symbol']} - {ticker_data['name']}")
                added += 1

        await session.commit()

        print("\n" + "=" * 60)
        print("Summary")
        print("=" * 60)
        print(f"  Added: {added}")
        print(f"  Skipped: {skipped}")
        print(f"  Total in DB: {added + skipped}")

        # List all tickers in DB
        result = await session.execute(select(Ticker).order_by(Ticker.symbol))
        all_tickers = result.scalars().all()

        print("\nTickers in database:")
        for t in all_tickers:
            status = "active" if t.is_active else "inactive"
            print(f"  {t.symbol:8} | {t.name:30} | {t.sector:20} | {status}")

    await engine.dispose()
    print("\nDone!")


if __name__ == "__main__":
    asyncio.run(seed_tickers())