"""SkillProof FastAPI entrypoint."""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.app.config import get_settings
from backend.app.db import init_db
from backend.app.routers import eval as eval_router
from backend.app.routers import models as models_router
from backend.app.routers import repos as repos_router
from backend.app.routers import sessions as sessions_router
from backend.app.schemas import HealthResponse
from backend.app.services.model_scanner import scan_all_local_models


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
    allow_origin_regex=r"^https://[a-zA-Z0-9-]+\.vercel\.app$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(repos_router.router)
app.include_router(sessions_router.router)
app.include_router(eval_router.router)
app.include_router(models_router.router)


@app.get("/", tags=["health"])
def root() -> dict[str, str]:
    """Friendly root response linking to API health, docs, and local frontend."""
    return {
        "service": "SkillProof API",
        "status": "ok",
        "health": "/api/health",
        "docs": "/docs",
        "frontend": "http://localhost:3000",
    }


@app.get("/api/health", response_model=HealthResponse, tags=["health"])
def health() -> HealthResponse:
    """Return service status, active LLM provider, and discovered local models."""
    active = get_settings()
    default_mode = "api" if active.llm_provider == "api" else "local_ollama"
    scan = scan_all_local_models(active.ollama_base_url)
    ready_models = [m for m in scan.models if m.status == "ready"]
    available = [m.name for m in ready_models]
    selected_local = ready_models[0].name if ready_models else None
    api_configured = bool(active.openai_api_key.strip())
    return HealthResponse(
        status="ok",
        provider=active.llm_provider,
        default_mode=default_mode,
        ollama_base_url=active.ollama_base_url,
        ollama_model=selected_local or active.ollama_model,
        ollama_reachable=scan.ollama_reachable,
        available_local_models=available,
        selected_local_model=selected_local,
        local_ready_count=scan.local_ready_count,
        api_configured=api_configured,
        api_key_configured=api_configured,
        api_model=active.openai_model,
    )
