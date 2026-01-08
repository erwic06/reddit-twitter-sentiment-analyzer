"""
News Scraper Service

Fetches financial news articles from multiple sources:
- Yahoo Finance (RSS feed + web scraping)
- Seeking Alpha (web scraping)
- Reuters (RSS feed)

Includes mock data fallback for development/testing.
"""

import asyncio
import hashlib
import logging
from abc import ABC, abstractmethod
from datetime import datetime, timedelta
from typing import Optional
from dataclasses import dataclass

import httpx
import feedparser
from bs4 import BeautifulSoup

from app.config import get_settings

logger = logging.getLogger(__name__)


@dataclass
class NewsArticle:
    """Represents a scraped news article."""
    ticker: str
    source: str
    title: str
    url: str
    content: Optional[str] = None
    published_at: Optional[datetime] = None

    @property
    def url_hash(self) -> str:
        """Generate a hash of the URL for deduplication."""
        return hashlib.md5(self.url.encode()).hexdigest()


class BaseNewsScraper(ABC):
    """Base class for news scrapers."""

    def __init__(self):
        self.settings = get_settings()
        self.client: Optional[httpx.AsyncClient] = None

    async def __aenter__(self):
        self.client = httpx.AsyncClient(
            timeout=self.settings.news_request_timeout,
            headers={"User-Agent": self.settings.news_user_agent},
            follow_redirects=True,
        )
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if self.client:
            await self.client.aclose()

    @abstractmethod
    async def fetch_articles(self, ticker: str) -> list[NewsArticle]:
        """Fetch articles for a given ticker symbol."""
        pass

    @property
    @abstractmethod
    def source_name(self) -> str:
        """Return the source name for this scraper."""
        pass


class YahooFinanceScraper(BaseNewsScraper):
    """Scraper for Yahoo Finance news via RSS feed."""

    @property
    def source_name(self) -> str:
        return "yahoo"

    def _get_rss_url(self, ticker: str) -> str:
        """Get the RSS feed URL for a ticker."""
        return f"https://feeds.finance.yahoo.com/rss/2.0/headline?s={ticker}&region=US&lang=en-US"

    async def fetch_articles(self, ticker: str) -> list[NewsArticle]:
        """Fetch articles from Yahoo Finance RSS feed."""
        articles = []

        try:
            url = self._get_rss_url(ticker)
            response = await self.client.get(url)
            response.raise_for_status()

            # Parse RSS feed
            feed = feedparser.parse(response.text)

            for entry in feed.entries[: self.settings.news_max_articles_per_source]:
                published_at = None
                if hasattr(entry, "published_parsed") and entry.published_parsed:
                    published_at = datetime(*entry.published_parsed[:6])

                # Clean up the title
                title = entry.get("title", "").strip()
                if not title:
                    continue

                articles.append(
                    NewsArticle(
                        ticker=ticker,
                        source=self.source_name,
                        title=title,
                        url=entry.get("link", ""),
                        content=entry.get("summary", ""),
                        published_at=published_at,
                    )
                )

            logger.info(f"Yahoo Finance: fetched {len(articles)} articles for {ticker}")

        except httpx.HTTPError as e:
            logger.warning(f"Yahoo Finance HTTP error for {ticker}: {e}")
        except Exception as e:
            logger.error(f"Yahoo Finance error for {ticker}: {e}")

        return articles


class SeekingAlphaScraper(BaseNewsScraper):
    """Scraper for Seeking Alpha news."""

    @property
    def source_name(self) -> str:
        return "seeking_alpha"

    def _get_news_url(self, ticker: str) -> str:
        """Get the news page URL for a ticker."""
        return f"https://seekingalpha.com/symbol/{ticker}/news"

    async def fetch_articles(self, ticker: str) -> list[NewsArticle]:
        """
        Fetch articles from Seeking Alpha.

        Note: Seeking Alpha has aggressive anti-scraping measures.
        This may not work reliably without additional headers/cookies.
        Falls back gracefully if blocked.
        """
        articles = []

        try:
            url = self._get_news_url(ticker)

            # Add extra headers to appear more like a browser
            headers = {
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "Accept-Language": "en-US,en;q=0.5",
                "Accept-Encoding": "gzip, deflate, br",
                "Connection": "keep-alive",
                "Upgrade-Insecure-Requests": "1",
            }

            response = await self.client.get(url, headers=headers)

            if response.status_code == 403:
                logger.warning(f"Seeking Alpha blocked request for {ticker} (403)")
                return articles

            response.raise_for_status()

            soup = BeautifulSoup(response.text, "lxml")

            # Seeking Alpha uses JavaScript heavily, so static scraping is limited
            # Look for article elements in the initial HTML
            article_elements = soup.select("article[data-test-id='post-list-item']")

            if not article_elements:
                # Try alternative selectors
                article_elements = soup.select("div[data-test-id='post-list'] article")

            for elem in article_elements[: self.settings.news_max_articles_per_source]:
                try:
                    # Find title link
                    title_elem = elem.select_one("a[data-test-id='post-list-item-title']")
                    if not title_elem:
                        title_elem = elem.select_one("h3 a") or elem.select_one("a")

                    if not title_elem:
                        continue

                    title = title_elem.get_text(strip=True)
                    href = title_elem.get("href", "")

                    if href and not href.startswith("http"):
                        href = f"https://seekingalpha.com{href}"

                    if not title or not href:
                        continue

                    articles.append(
                        NewsArticle(
                            ticker=ticker,
                            source=self.source_name,
                            title=title,
                            url=href,
                            content=None,
                            published_at=None,
                        )
                    )
                except Exception as e:
                    logger.debug(f"Error parsing SA article element: {e}")
                    continue

            logger.info(f"Seeking Alpha: fetched {len(articles)} articles for {ticker}")

        except httpx.HTTPError as e:
            logger.warning(f"Seeking Alpha HTTP error for {ticker}: {e}")
        except Exception as e:
            logger.error(f"Seeking Alpha error for {ticker}: {e}")

        return articles


class ReutersScraper(BaseNewsScraper):
    """Scraper for Reuters news via Google News RSS."""

    @property
    def source_name(self) -> str:
        return "reuters"

    def _get_search_url(self, ticker: str, company_name: str) -> str:
        """Get Google News RSS URL filtered for Reuters."""
        # Use company name for better results
        query = f"{company_name} stock site:reuters.com"
        encoded_query = query.replace(" ", "+")
        return f"https://news.google.com/rss/search?q={encoded_query}&hl=en-US&gl=US&ceid=US:en"

    async def fetch_articles(
        self, ticker: str, company_name: Optional[str] = None
    ) -> list[NewsArticle]:
        """Fetch Reuters articles via Google News RSS."""
        articles = []

        if not company_name:
            company_name = ticker

        try:
            url = self._get_search_url(ticker, company_name)
            response = await self.client.get(url)
            response.raise_for_status()

            feed = feedparser.parse(response.text)

            for entry in feed.entries[: self.settings.news_max_articles_per_source]:
                # Filter for actual Reuters links
                link = entry.get("link", "")
                if "reuters.com" not in link.lower():
                    continue

                published_at = None
                if hasattr(entry, "published_parsed") and entry.published_parsed:
                    published_at = datetime(*entry.published_parsed[:6])

                title = entry.get("title", "").strip()
                # Remove " - Reuters" suffix if present
                if title.endswith(" - Reuters"):
                    title = title[:-10].strip()

                if not title:
                    continue

                articles.append(
                    NewsArticle(
                        ticker=ticker,
                        source=self.source_name,
                        title=title,
                        url=link,
                        content=entry.get("summary", ""),
                        published_at=published_at,
                    )
                )

            logger.info(f"Reuters: fetched {len(articles)} articles for {ticker}")

        except httpx.HTTPError as e:
            logger.warning(f"Reuters HTTP error for {ticker}: {e}")
        except Exception as e:
            logger.error(f"Reuters error for {ticker}: {e}")

        return articles


class NewsAggregator:
    """Aggregates news from multiple sources."""

    def __init__(self):
        self.settings = get_settings()

    async def fetch_all_sources(
        self,
        ticker: str,
        company_name: Optional[str] = None,
        sources: Optional[list[str]] = None,
    ) -> list[NewsArticle]:
        """
        Fetch articles from all configured sources for a ticker.

        Args:
            ticker: Stock ticker symbol (e.g., "GOOGL")
            company_name: Full company name for better search results
            sources: List of sources to use (default: all)

        Returns:
            Combined list of articles from all sources
        """
        all_articles = []
        available_sources = ["yahoo", "seeking_alpha", "reuters"]

        if sources:
            available_sources = [s for s in sources if s in available_sources]

        tasks = []

        # Create tasks for each source
        if "yahoo" in available_sources:
            tasks.append(self._fetch_yahoo(ticker))

        if "seeking_alpha" in available_sources:
            tasks.append(self._fetch_seeking_alpha(ticker))

        if "reuters" in available_sources:
            tasks.append(self._fetch_reuters(ticker, company_name))

        # Run all scrapers concurrently
        results = await asyncio.gather(*tasks, return_exceptions=True)

        for result in results:
            if isinstance(result, Exception):
                logger.error(f"Scraper error: {result}")
            elif isinstance(result, list):
                all_articles.extend(result)

        # Deduplicate by URL
        seen_urls = set()
        unique_articles = []
        for article in all_articles:
            if article.url not in seen_urls:
                seen_urls.add(article.url)
                unique_articles.append(article)

        logger.info(
            f"Total articles for {ticker}: {len(unique_articles)} "
            f"(from {len(all_articles)} with {len(all_articles) - len(unique_articles)} duplicates)"
        )

        return unique_articles

    async def _fetch_yahoo(self, ticker: str) -> list[NewsArticle]:
        async with YahooFinanceScraper() as scraper:
            return await scraper.fetch_articles(ticker)

    async def _fetch_seeking_alpha(self, ticker: str) -> list[NewsArticle]:
        async with SeekingAlphaScraper() as scraper:
            return await scraper.fetch_articles(ticker)

    async def _fetch_reuters(
        self, ticker: str, company_name: Optional[str]
    ) -> list[NewsArticle]:
        async with ReutersScraper() as scraper:
            return await scraper.fetch_articles(ticker, company_name)


# =============================================================================
# Mock Data for Development/Testing
# =============================================================================

MOCK_ARTICLES = {
    "AAPL": [
        {"title": "Apple's AI Strategy Shows Promise as Services Revenue Grows", "sentiment": "bullish"},
        {"title": "iPhone Sales Steady Amid Global Economic Uncertainty", "sentiment": "neutral"},
        {"title": "Apple Faces Antitrust Scrutiny in EU Over App Store Policies", "sentiment": "bearish"},
    ],
    "GOOGL": [
        {"title": "Alphabet's Gemini AI Gains Ground Against ChatGPT", "sentiment": "bullish"},
        {"title": "Google Cloud Revenue Beats Expectations", "sentiment": "bullish"},
        {"title": "YouTube Ad Revenue Slows as Advertisers Pull Back", "sentiment": "bearish"},
    ],
    "MSFT": [
        {"title": "Microsoft's Copilot Adoption Accelerates Enterprise AI Shift", "sentiment": "bullish"},
        {"title": "Azure Growth Remains Strong in Cloud Market", "sentiment": "bullish"},
        {"title": "Gaming Revenue Flat as Xbox Sales Decline", "sentiment": "neutral"},
    ],
    "NVDA": [
        {"title": "NVIDIA Dominates Data Center GPU Market as AI Demand Soars", "sentiment": "bullish"},
        {"title": "Analysts Raise NVIDIA Price Targets on AI Momentum", "sentiment": "bullish"},
        {"title": "Supply Constraints May Limit NVIDIA's Near-Term Growth", "sentiment": "neutral"},
    ],
    "AMZN": [
        {"title": "AWS Maintains Cloud Leadership Despite Competition", "sentiment": "bullish"},
        {"title": "Amazon Prime Day Sets New Sales Records", "sentiment": "bullish"},
        {"title": "Labor Costs Pressure Amazon's Retail Margins", "sentiment": "bearish"},
    ],
    "META": [
        {"title": "Meta's Reality Labs Losses Weigh on Profitability", "sentiment": "bearish"},
        {"title": "Instagram Reels Drives Ad Revenue Growth", "sentiment": "bullish"},
        {"title": "Meta's AI Tools Boost Advertiser ROI", "sentiment": "bullish"},
    ],
    "TSLA": [
        {"title": "Tesla Cybertruck Production Ramps Up", "sentiment": "bullish"},
        {"title": "EV Price Wars Squeeze Tesla Margins", "sentiment": "bearish"},
        {"title": "Tesla's FSD Progress Faces Regulatory Hurdles", "sentiment": "neutral"},
    ],
    "JPM": [
        {"title": "JPMorgan Posts Record Trading Revenue", "sentiment": "bullish"},
        {"title": "Investment Banking Fees Recover as Deal Activity Picks Up", "sentiment": "bullish"},
        {"title": "Commercial Real Estate Exposure Raises Concerns", "sentiment": "bearish"},
    ],
    "V": [
        {"title": "Visa Transaction Volume Hits All-Time High", "sentiment": "bullish"},
        {"title": "Cross-Border Travel Spending Boosts Visa Revenue", "sentiment": "bullish"},
        {"title": "Visa Faces Increased Competition from Digital Wallets", "sentiment": "neutral"},
    ],
    "BRK.B": [
        {"title": "Berkshire's Cash Pile Reaches Record Levels", "sentiment": "neutral"},
        {"title": "Insurance Underwriting Profits Surge", "sentiment": "bullish"},
        {"title": "Buffett Reduces Apple Stake in Portfolio Rebalance", "sentiment": "neutral"},
    ],
}


def get_mock_articles(ticker: str, count: int = 10) -> list[NewsArticle]:
    """
    Get mock news articles for testing.

    Args:
        ticker: Stock ticker symbol
        count: Number of articles to return

    Returns:
        List of mock NewsArticle objects
    """
    import random

    articles = []
    mock_data = MOCK_ARTICLES.get(ticker, MOCK_ARTICLES.get("AAPL", []))

    sources = ["yahoo", "seeking_alpha", "reuters"]
    base_time = datetime.now()

    for i in range(min(count, len(mock_data) * 3)):
        mock = mock_data[i % len(mock_data)]
        source = sources[i % len(sources)]

        articles.append(
            NewsArticle(
                ticker=ticker,
                source=source,
                title=f"{mock['title']} - Update {i+1}" if i >= len(mock_data) else mock["title"],
                url=f"https://example.com/{ticker.lower()}/news/{i+1}",
                content=f"Full article content about {ticker}...",
                published_at=base_time - timedelta(hours=random.randint(1, 72)),
            )
        )

    random.shuffle(articles)
    return articles[:count]


# Singleton instance
_news_aggregator: Optional[NewsAggregator] = None


def get_news_aggregator() -> NewsAggregator:
    """Get the news aggregator singleton."""
    global _news_aggregator
    if _news_aggregator is None:
        _news_aggregator = NewsAggregator()
    return _news_aggregator