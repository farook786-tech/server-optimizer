import time
from typing import AsyncGenerator, Tuple
from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from backend.app.core.config import settings
from backend.app.core.logging import logger
from backend.app.models.base import Base

# Format database URL if needed
_db_url = settings.DATABASE_URL
if _db_url.startswith("postgresql://"):
    _db_url = _db_url.replace("postgresql://", "postgresql+asyncpg://", 1)

# Configure Async Engine with connection pooling
_connect_args = {"timeout": 2.0} if "asyncpg" in _db_url else ({"timeout": 30} if "sqlite" in _db_url else {})
engine: AsyncEngine = create_async_engine(
    _db_url,
    echo=settings.DEBUG,
    future=True,
    pool_pre_ping=True,
    connect_args=_connect_args,
    pool_size=10 if "postgresql" in _db_url else 5,
    max_overflow=20 if "postgresql" in _db_url else 0,
)

# Async Session Factory
async_session_factory = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autocommit=False,
    autoflush=False,
)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """
    FastAPI dependency that yields an async database session per request.
    Rolls back transaction automatically if an exception occurs.
    """
    async with async_session_factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


async def init_db() -> None:
    """
    Initialize database schema (creates tables if not present).
    Gracefully falls back to local SQLite if PostgreSQL is offline during local test/dev runs.
    """
    global engine, async_session_factory
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        logger.info("Database schema verified and initialized on configured target.")
    except Exception as exc:
        if settings.is_production:
            logger.critical(f"Production database connection failed ({exc}). Refusing to downgrade to SQLite.")
            raise
        if "postgresql" in str(engine.url):
            logger.warning(f"PostgreSQL connection refused ({exc}). Initializing local SQLite database for test/dev mode.")
            fallback_url = "sqlite+aiosqlite:///./inframind.db"
            engine = create_async_engine(
                fallback_url,
                echo=settings.DEBUG,
                future=True,
                connect_args={"timeout": 30},
            )
            async_session_factory = async_sessionmaker(
                bind=engine,
                class_=AsyncSession,
                expire_on_commit=False,
                autocommit=False,
                autoflush=False,
            )
            async with engine.begin() as conn:
                await conn.execute(text("PRAGMA journal_mode=WAL"))
                await conn.execute(text("PRAGMA synchronous=NORMAL"))
                await conn.execute(text("PRAGMA busy_timeout=5000"))
                await conn.run_sync(Base.metadata.create_all)
            logger.info("Local SQLite database initialized successfully.")
        else:
            raise


async def check_database_health() -> Tuple[bool, str, float]:
    """
    Execute active SELECT 1 ping against the database.
    Returns: (is_healthy, message, latency_ms)
    """
    start_time = time.perf_counter()
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        latency_ms = round((time.perf_counter() - start_time) * 1000, 2)
        return True, "Database operational", latency_ms
    except Exception as exc:
        latency_ms = round((time.perf_counter() - start_time) * 1000, 2)
        logger.error(f"Database health check failed: {str(exc)}")
        return False, f"Database unreachable: {str(exc)}", latency_ms
