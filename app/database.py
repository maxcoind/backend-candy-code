from logging import getLogger

from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker, create_async_engine
from sqlmodel import SQLModel
from sqlmodel.ext.asyncio.session import AsyncSession

from .models import Payment  # noqa: F401 - Import to register model with SQLModel
from .config import settings

log = getLogger("database")


def getEngine(database_url: str) -> AsyncEngine:
    """Create and return an async SQLAlchemy engine."""
    return create_async_engine(database_url, echo=True, future=True)


async def create_db_and_tables(async_engine: AsyncEngine):
    """Create database and all defined tables."""
    log.info("Creating database and tables...")
    async with async_engine.begin() as conn:
        await conn.run_sync(SQLModel.metadata.create_all)


datbase_engine = getEngine(settings.db.url)

async_session = async_sessionmaker(
    bind=datbase_engine, expire_on_commit=False, class_=AsyncSession
)


async def getDbSession():
    """Dependency to provide a session per request."""
    async with async_session() as session:
        try:
            yield session
        finally:
            # The context manager 'async with' handles closing automatically,
            # but we can explicitly ensure cleanup here if needed.
            await session.close()
