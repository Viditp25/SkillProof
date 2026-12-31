"""Universal local model discovery endpoints."""

from dataclasses import asdict

from fastapi import APIRouter, Query

from backend.app.schemas import LocalModelItem, LocalModelsResponse
from backend.app.services.model_scanner import scan_all_local_models

router = APIRouter(prefix="/api/models", tags=["models"])


@router.get("/local", response_model=LocalModelsResponse)
def get_local_models(
    custom_base_url: str | None = Query(default=None),
    custom_dir: str | None = Query(default=None),
) -> LocalModelsResponse:
    """Scan live local inference servers and on-disk model caches."""
    res = scan_all_local_models(
        custom_base_url=custom_base_url,
        custom_dir=custom_dir,
    )
    rec_name = None
    if res.recommended_id:
        match = next((m for m in res.models if m.id == res.recommended_id), None)
        rec_name = match.name if match else None
    return LocalModelsResponse(
        ollama_reachable=res.ollama_reachable,
        local_ready_count=res.local_ready_count,
        recommended_id=res.recommended_id,
        recommended_model=rec_name,
        scanned_sources=res.scanned_sources,
        scan_ms=res.scan_ms,
        models=[LocalModelItem(**asdict(m)) for m in res.models],
    )
