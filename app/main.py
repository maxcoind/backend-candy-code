from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI
from sqlalchemy import text

from .api import router as payments_router
from .api.auth import router as auth_router
from .config import settings
from .database import create_db_and_tables, datbase_engine
from .logger import get_logger, setup_logging


setup_logging(settings.LOG_LEVEL)
logger = get_logger("main")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Manage application lifespan - startup and shutdown events."""
    logger.info("Initializing database models...")
    await create_db_and_tables(datbase_engine)
    logger.info("Database models initialized successfully")
    yield
    logger.info("Shutting down...")
    await datbase_engine.dispose()
    logger.info("Database engine disposed")


app = FastAPI(lifespan=lifespan)

app.include_router(auth_router, prefix="/api/v1/auth", tags=["auth"])
app.include_router(payments_router, prefix="/api/v1/payments", tags=["payments"])


@app.get("/health")
async def health_check():
    """Health check endpoint to verify application and database status."""
    try:
        async with datbase_engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        return {"status": "ok", "database": "connected"}
    except Exception as e:
        logger.error(f"Database health check failed: {e}")
        return {"status": "error", "database": "disconnected"}


if __name__ == "__main__":
    uvicorn.run("app.main:app")
