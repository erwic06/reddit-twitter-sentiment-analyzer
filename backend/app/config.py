from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    # Database
    database_url: str = "postgresql+asyncpg://sentiment:sentiment_pass@localhost:5432/sentiment_db"

    # Redis
    redis_url: str = "redis://localhost:6379"

    # App Settings
    environment: str = "development"
    log_level: str = "INFO"

    # Cache TTLs (in seconds)
    cache_ttl_today: int = 300  # 5 minutes
    cache_ttl_history: int = 3600  # 1 hour
    cache_ttl_forecast: int = 3600  # 1 hour
    cache_ttl_inference: int = 86400  # 24 hours

    # News Scraping Settings
    news_request_timeout: int = 30  # seconds
    news_request_delay: float = 1.0  # delay between requests to avoid rate limits
    news_max_articles_per_source: int = 20  # max articles to fetch per ticker per source
    news_user_agent: str = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


@lru_cache
def get_settings() -> Settings:
    """Get cached settings instance."""
    return Settings()