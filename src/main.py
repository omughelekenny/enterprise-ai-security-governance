from contextlib import asynccontextmanager

from fastapi import FastAPI

from src.api import assets
from src.core.config import settings
from src.database.database import Base, engine
import src.models  # noqa: F401  (registers tables)


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(engine)
    yield


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="Intelligence. Security. Accountability.",
    lifespan=lifespan,
)
app.include_router(assets.router)


@app.get("/health", tags=["System"])
def health():
    return {
        "status": "ok",
        "product": "Aegis AI Governance",
        "version": settings.app_version,
    }
