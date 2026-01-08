from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from sqlalchemy.orm import declarative_base

from app.config import get_settings

# Create async engine
engine = None
async_session_factory = None

# Base class for models
Base = declarative_base()


async def init_db():
    """Initialize database connection."""
    global engine, async_session_factory

    settings = get_settings()
    engine = create_async_engine(
        settings.database_url,
        echo=settings.environment == "development",
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=10,
    )

    async_session_factory = async_sessionmaker(
        engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )


async def close_db():
    """Close database connection."""
    global engine
    if engine:
        await engine.dispose()


async def get_db() -> AsyncSession:
    """Get database session for dependency injection."""
    if not async_session_factory:
        raise RuntimeError("Database not initialized. Call init_db() first.")

    async with async_session_factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()