from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI

from src.ai_engine import ollama_client
from src.api import (
    advisories,
    assets,
    audit,
    auth,
    compliance,
    governance,
    monitoring,
    red_team,
    risk,
    security,
)
from src.api.deps import get_current_user
from src.core.config import settings
from src.database.database import Base, engine
from src.models import User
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
app.include_router(advisories.router)
app.include_router(auth.router)
app.include_router(auth.users_router)
app.include_router(audit.router)
app.include_router(governance.policies_router)
app.include_router(governance.responsibilities_router)
app.include_router(governance.governance_router)
app.include_router(compliance.router)
app.include_router(risk.router)
app.include_router(security.router)
app.include_router(red_team.router)
app.include_router(monitoring.router)


@app.get("/health", tags=["System"])
def health():
    return {
        "status": "ok",
        "product": "Aegis AI Governance",
        "version": settings.app_version,
    }


@app.get("/system/ai-status", tags=["System"])
def ai_status(user: User = Depends(get_current_user)):
    return ollama_client.check_status()

from src.core.splunk import register_hooks
register_hooks()
