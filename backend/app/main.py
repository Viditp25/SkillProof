"""SkillProof FastAPI entrypoint."""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.app.config import get_settings
from backend.app.db import init_db
from backend.app.routers import eval as eval_router
from backend.app.routers import repos as repos_router
from backend.app.routers import sessions as sessions_router
from backend.app.schemas import HealthResponse
from backend.app.services.llm_client import LLMClient


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield


settings = get_settings()

app = FastAPI(
    title="SkillProof API",
    description="Repository-aware code-defense practice and mentor-assisted review (Team ShunyaTech — Build Setu 2026).",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(repos_router.router)
app.include_router(sessions_router.router)
app.include_router(eval_router.router)


@app.get("/api/health", response_model=HealthResponse, tags=["health"])
def health() -> HealthResponse:
    """Return service status, active LLM provider, and Ollama reachability."""
    active = get_settings()
    client = LLMClient()
    default_mode = "api" if active.llm_provider == "api" else "local_ollama"
    return HealthResponse(
        status="ok",
        provider=active.llm_provider,
        default_mode=default_mode,
        ollama_base_url=active.ollama_base_url,
        ollama_model=active.ollama_model,
        ollama_reachable=client.check_ollama_reachable(),
        api_configured=bool(active.openai_api_key),
        api_model=active.openai_model,
    )
