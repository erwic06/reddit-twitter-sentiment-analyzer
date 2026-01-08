from datetime import date
from typing import Optional
from pydantic import BaseModel, Field


class DailySentimentResponse(BaseModel):
    """Response model for daily sentiment data."""

    date: date
    bullish_pct: float = Field(..., ge=0, le=1, description="Bullish percentage (0-1)")
    neutral_pct: float = Field(..., ge=0, le=1, description="Neutral percentage (0-1)")
    bearish_pct: float = Field(..., ge=0, le=1, description="Bearish percentage (0-1)")
    post_count: int = Field(..., ge=0, description="Number of posts analyzed")
    avg_confidence: Optional[float] = Field(None, ge=0, le=1, description="Average model confidence")

    class Config:
        from_attributes = True


class SentimentDataPoint(BaseModel):
    """Single data point for history/forecast."""

    date: date
    bullish_pct: float
    neutral_pct: float
    bearish_pct: float
    post_count: Optional[int] = None
    is_forecast: bool = False


class SentimentHistoryResponse(BaseModel):
    """Response model for sentiment history."""

    days_requested: int
    data: list[SentimentDataPoint]


class SentimentForecastResponse(BaseModel):
    """Response model for sentiment forecast."""

    days_requested: int
    data: list[SentimentDataPoint]
    model_type: str = "prophet"  # or "lstm" in future
    confidence_level: float = 0.95
