from fastapi import APIRouter, HTTPException

from models.analysis import ArchRequest
from utils.jobs import create_job, find_active_job, public_job, start_job
from utils.cache import analysis_cache, repo_cache

from .analyzer import analyze_architecture
from .graph_builder import build_react_flow_graph, build_workflow_from_analysis

router = APIRouter()


@router.post("/analyze")
async def analyze(request: ArchRequest):
    if request.repo_id not in repo_cache:
        raise HTTPException(status_code=404, detail="Repository not loaded")
    try:
        # Force fresh analysis - clear any cached data for this repo
        if request.repo_id in analysis_cache:
            del analysis_cache[request.repo_id]
            
        analysis = await analyze_architecture(repo_cache[request.repo_id])
        graph = build_react_flow_graph(analysis)
        result = {"analysis": analysis, "graph": graph}
        analysis_cache[request.repo_id] = result
        return result
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.post("/analyze/start")
async def start_analysis(request: ArchRequest):
    if request.repo_id not in repo_cache:
        raise HTTPException(status_code=404, detail="Repository not loaded")

    # Clear any stale cached analysis for this repo to ensure fresh analysis
    if request.repo_id in analysis_cache:
        del analysis_cache[request.repo_id]

    existing = find_active_job("architecture", request.repo_id)
    if existing:
        return public_job(existing)

    job = create_job("architecture", request.repo_id)

    async def run():
        analysis = await analyze_architecture(repo_cache[request.repo_id])
        graph = build_react_flow_graph(analysis)
        result = {"analysis": analysis, "graph": graph}
        analysis_cache[request.repo_id] = result
        return result

    start_job(job, run)
    return public_job(job)


@router.get("/analyze/jobs/{job_id}")
async def get_analysis_job(job_id: str):
    from utils.cache import job_cache

    job = job_cache.get(job_id)
    if not job or job.get("kind") != "architecture":
        raise HTTPException(status_code=404, detail="Architecture job not found")
    return public_job(job)


@router.get("/{repo_id}/cached")
async def get_cached_analysis(repo_id: str):
    if repo_id not in repo_cache:
        raise HTTPException(status_code=404, detail="Repository not loaded")
    return analysis_cache.get(repo_id) or {"analysis": None, "graph": None}


@router.get("/{repo_id}/workflow")
async def get_workflow(repo_id: str):
    """Generate workflow diagram from architecture analysis."""
    if repo_id not in repo_cache:
        raise HTTPException(status_code=404, detail="Repository not loaded")
    
    # Get or create architecture analysis
    if repo_id not in analysis_cache:
        analysis = await analyze_architecture(repo_cache[repo_id])
        graph = build_react_flow_graph(analysis)
        analysis_cache[repo_id] = {"analysis": analysis, "graph": graph}
    
    cached = analysis_cache[repo_id]
    workflow = build_workflow_from_analysis(cached["analysis"])
    
    return {
        "workflow": workflow,
        "source": "architecture_analysis"
    }
