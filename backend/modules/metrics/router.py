from fastapi import APIRouter, HTTPException

from utils.cache import metrics_cache, repo_cache
from utils.jobs import create_job, find_active_job, public_job, start_job

from .metrics_engine import compute_engineering_metrics

router = APIRouter()


@router.get("/{repo_id}")
async def get_metrics(repo_id: str):
    try:
        if repo_id in metrics_cache:
            return metrics_cache[repo_id]
        metrics = await compute_engineering_metrics(repo_id)
        metrics_cache[repo_id] = metrics
        return metrics
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.post("/{repo_id}/start")
async def start_metrics(repo_id: str):
    if repo_id not in repo_cache:
        raise HTTPException(status_code=404, detail="Repository not loaded")

    # Clear any stale cached metrics for this repo to ensure fresh analysis
    if repo_id in metrics_cache:
        del metrics_cache[repo_id]

    existing = find_active_job("metrics", repo_id)
    if existing:
        return public_job(existing)

    job = create_job("metrics", repo_id)

    async def run():
        metrics = await compute_engineering_metrics(repo_id)
        metrics_cache[repo_id] = metrics
        return metrics

    start_job(job, run)
    return public_job(job)


@router.get("/jobs/{job_id}")
async def get_metrics_job(job_id: str):
    from utils.cache import job_cache

    job = job_cache.get(job_id)
    if not job or job.get("kind") != "metrics":
        raise HTTPException(status_code=404, detail="Metrics job not found")
    return public_job(job)
