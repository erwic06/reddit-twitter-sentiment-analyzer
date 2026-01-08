from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.database import init_db, close_db
from app.services.cache_service import init_redis, close_redis


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Manage application startup and shutdown."""
    settings = get_settings()

    # Startup
    print(f"Starting application in {settings.environment} mode...")
    await init_db()
    await init_redis()
    print("Database and Redis connections established.")

    yield

    # Shutdown
    print("Shutting down application...")
    await close_db()
    await close_redis()
    print("Connections closed.")


app = FastAPI(
    title="Financial Market Sentiment Analyzer",
    description="Analyzes Reddit posts to predict financial market sentiment using FinBERT",
    version="1.0.0",
    lifespan=lifespan,
)

# Configure CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
async def health_check():
    """Health check endpoint."""
    return {
        "status": "healthy",
        "service": "sentiment-analyzer",
        "version": "1.0.0",
    }


@app.get("/api/sentiment/today")
async def get_today_sentiment():
    """Get today's aggregate sentiment. (Placeholder for Phase 6)"""
    return {
        "date": "2025-12-20",
        "bullish_pct": 0.0,
        "neutral_pct": 0.0,
        "bearish_pct": 0.0,
        "post_count": 0,
        "message": "Placeholder - sentiment analysis not yet implemented",
    }


@app.get("/api/sentiment/history")
async def get_sentiment_history(days: int = 10):
    """Get historical sentiment data. (Placeholder for Phase 6)"""
    return {
        "days_requested": days,
        "data": [],
        "message": "Placeholder - historical data not yet available",
    }


@app.get("/api/sentiment/forecast")
async def get_sentiment_forecast(days: int = 10):
    """Get sentiment forecast. (Placeholder for Phase 6)"""
    return {
        "days_requested": days,
        "data": [],
        "message": "Placeholder - forecasting not yet implemented",
    }