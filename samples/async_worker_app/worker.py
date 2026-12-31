"""Async worker service demonstrating concurrency and error handling."""

import asyncio
import json
from pathlib import Path

import httpx
from fastapi import BackgroundTasks, FastAPI, HTTPException
from pydantic import BaseModel

app = FastAPI(title="Async Worker Service")

WEBHOOK_TIMEOUT_SEC = 5.0
MAX_RETRIES = 3


class JobPayload(BaseModel):
    """Input payload for dispatching an async webhook job."""

    job_id: str
    target_url: str
    payload: dict[str, str]


async def fetch_remote_status(url: str) -> dict[str, str]:
    """Fetch JSON status from an external endpoint using httpx."""
    async with httpx.AsyncClient(timeout=WEBHOOK_TIMEOUT_SEC) as client:
        response = await client.get(url)
        response.raise_for_status()
        return response.json()


async def dispatch_webhook(job: JobPayload) -> bool:
    """Deliver a webhook payload with bounded retries."""
    for attempt in range(MAX_RETRIES):
        try:
            async with httpx.AsyncClient(timeout=WEBHOOK_TIMEOUT_SEC) as client:
                response = await client.post(job.target_url, json=job.payload)
                response.raise_for_status()
            return True
        except httpx.HTTPError:
            if attempt == MAX_RETRIES - 1:
                raise HTTPException(
                    status_code=502,
                    detail="Webhook delivery failed after retries",
                )
            await asyncio.sleep(0.25 * (attempt + 1))
    return False


def persist_job_log(log_path: str, record: dict[str, str]) -> None:
    """Append a structured JSON line to the job log file."""
    path = Path(log_path)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record) + "\n")


@app.post("/jobs")
async def enqueue_job(job: JobPayload, background_tasks: BackgroundTasks) -> dict[str, str]:
    """Validate and schedule a webhook job."""
    if not job.target_url.startswith("https://"):
        raise HTTPException(status_code=400, detail="Only HTTPS targets are allowed")
    background_tasks.add_task(dispatch_webhook, job)
    return {"status": "queued", "job_id": job.job_id}


@app.get("/health/upstream")
async def check_upstream(url: str) -> dict[str, str]:
    """Check upstream service status asynchronously."""
    try:
        data = await fetch_remote_status(url)
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail=f"Upstream error: {exc}")
    return {"status": "ok", "upstream": data.get("status", "unknown")}
