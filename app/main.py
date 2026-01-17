from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from .api import payments_router
from .api.auth import router as auth_router
from .api.telegram_users import router as telegram_users_router
from .websocket.routes import router as ws_router
from .config import settings
from .database import create_db_and_tables, get_engine
from .logger import get_logger, setup_logging

setup_logging(settings.LOG_LEVEL, settings.LOG_FORMAT, settings.LOG_FILE)
logger = get_logger("main")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Manage application lifespan - startup and shutdown events."""
    logger.info("Initializing database models...")
    await create_db_and_tables(get_engine())
    logger.info("Database models initialized successfully")
    yield
    logger.info("Shutting down...")
    await get_engine().dispose()
    logger.info("Database engine disposed")


app = FastAPI(lifespan=lifespan)

app.include_router(auth_router, prefix="/api/v1/auth", tags=["auth"])
app.include_router(payments_router, prefix="/api/v1/payments", tags=["payments"])
app.include_router(
    telegram_users_router, prefix="/api/v1/telegram-users", tags=["telegram-users"]
)
app.include_router(ws_router, prefix="/ws", tags=["websocket"])

origins = [
    "http://localhost:3000",
    "http://127.0.0.1:3000",
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,  # Allows specific origins
    allow_credentials=True,  # Allows cookies to be included in requests
    allow_methods=["*"],  # Allows all methods (GET, POST, PUT, etc.)
    allow_headers=["*"],  # Allows all headers
)


@app.get("/health")
async def health_check():
    """Health check endpoint to verify application and database status."""
    try:
        async with get_engine().connect() as conn:
            await conn.execute(text("SELECT 1"))
        return {"status": "ok", "database": "connected"}
    except Exception as e:
        logger.error(f"Database health check failed: {e}")
        return {"status": "error", "database": "disconnected"}


if __name__ == "__main__":
    uvicorn.run("app.main:app")
