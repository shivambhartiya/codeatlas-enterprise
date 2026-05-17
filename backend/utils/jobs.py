"""Small in-memory background job runner for long IBM Bob tasks."""

from __future__ import annotations

import asyncio
import logging
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Awaitable, Callable

from core.config import settings
from utils.cache import job_cache


JobFactory = Callable[[], Awaitable[dict[str, Any]]]
logger = logging.getLogger(__name__)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _parse_time(value: str | None) -> datetime:
    if not value:
        return datetime.now(timezone.utc)
    return datetime.fromisoformat(value)


def _seconds_since(value: str | None) -> float:
    return round((datetime.now(timezone.utc) - _parse_time(value)).total_seconds(), 1)


def _runtime_seconds(job: dict[str, Any]) -> float | None:
    started_at = job.get("started_at")
    if not started_at:
        return None
    finished_at = job.get("finished_at")
    end = _parse_time(finished_at) if finished_at else datetime.now(timezone.utc)
    return round((end - _parse_time(started_at)).total_seconds(), 1)


def _is_stale(job: dict[str, Any]) -> bool:
    if job.get("status") not in {"queued", "running"}:
        return False
    max_age = timedelta(seconds=settings.BOB_TIMEOUT_SECONDS + 120)
    return datetime.now(timezone.utc) - _parse_time(job.get("updated_at")) > max_age


def find_active_job(kind: str, repo_id: str, payload: dict[str, Any] | None = None) -> dict[str, Any] | None:
    normalized_payload = payload or {}
    for job in job_cache.values():
        if job.get("kind") != kind or job.get("repo_id") != repo_id:
            continue
        if job.get("payload", {}) != normalized_payload:
            continue
        if _is_stale(job):
            job["status"] = "failed"
            job["message"] = "Timed out"
            job["error"] = "IBM Bob took too long and the job was marked stale. Start it again."
            job["finished_at"] = _now()
            job["updated_at"] = _now()
            continue
        if job.get("status") in {"queued", "running", "completed"}:
            return job
    return None


def create_job(kind: str, repo_id: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
    job_id = str(uuid.uuid4())
    job = {
        "job_id": job_id,
        "kind": kind,
        "repo_id": repo_id,
        "payload": payload or {},
        "status": "queued",
        "message": "Queued",
        "created_at": _now(),
        "started_at": None,
        "finished_at": None,
        "updated_at": _now(),
        "result": None,
        "error": None,
    }
    job_cache[job_id] = job
    return job


def public_job(job: dict[str, Any]) -> dict[str, Any]:
    runtime = _runtime_seconds(job)
    return {
        "job_id": job["job_id"],
        "kind": job["kind"],
        "repo_id": job["repo_id"],
        "payload": job.get("payload", {}),
        "status": job["status"],
        "message": job.get("message", ""),
        "created_at": job.get("created_at"),
        "started_at": job.get("started_at"),
        "finished_at": job.get("finished_at"),
        "updated_at": job.get("updated_at"),
        "elapsed_seconds": _seconds_since(job.get("created_at")),
        "runtime_seconds": runtime,
        "timeout_seconds": settings.BOB_TIMEOUT_SECONDS,
        "result": job.get("result") if job["status"] == "completed" else None,
        "error": job.get("error") if job["status"] == "failed" else None,
    }


def start_job(job: dict[str, Any], factory: JobFactory) -> None:
    asyncio.create_task(_run_job(job["job_id"], factory))


async def _run_job(job_id: str, factory: JobFactory) -> None:
    job = job_cache[job_id]
    job["status"] = "running"
    job["message"] = "IBM Bob is working"
    job["started_at"] = _now()
    job["updated_at"] = _now()
    try:
        result = await asyncio.wait_for(factory(), timeout=settings.BOB_TIMEOUT_SECONDS + 90)
        job["status"] = "completed"
        job["message"] = "Completed"
        job["result"] = result
    except asyncio.TimeoutError:
        job["status"] = "failed"
        job["message"] = "Timed out"
        job["error"] = "IBM Bob exceeded the background job timeout. Please retry this section."
    except Exception as exc:
        job["status"] = "failed"
        job["message"] = "Failed"
        job["error"] = str(exc)
        logger.exception("Background %s job %s failed for repo %s.", job.get("kind"), job_id, job.get("repo_id"))
    finally:
        job["finished_at"] = _now()
        job["updated_at"] = _now()


def list_public_jobs(repo_id: str | None = None) -> list[dict[str, Any]]:
    jobs = list(job_cache.values())
    if repo_id:
        jobs = [job for job in jobs if job.get("repo_id") == repo_id]
    jobs.sort(key=lambda item: item.get("created_at", ""), reverse=True)
    return [public_job(job) for job in jobs]
