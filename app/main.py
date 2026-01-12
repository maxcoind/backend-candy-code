from contextlib import asynccontextmanager

from fastapi import FastAPI

from .config import settings
from .logger import get_logger, setup_logging

setup_logging(settings.LOG_LEVEL)
logger = get_logger("main")


@asynccontextmanager
async def lifespan(app: FastAPI):
    yield


app = FastAPI(lifespan=lifespan)


@app.get("/health")
async def health_check():
    return {"status": "ok"}
    return {"status": "error"}
