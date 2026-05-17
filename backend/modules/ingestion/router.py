from fastapi import APIRouter, HTTPException

from pathlib import Path

from models.repo import LocalRepoRequest, RepoRequest, RepoResponse
from utils.cache import repo_cache

from .detector import detect_technologies
from .parser import parse_dependencies
from .scanner import ingest_repository, scan_structure

router = APIRouter()


@router.post("/ingest", response_model=RepoResponse)
async def ingest_repo(request: RepoRequest):
    """Clone and scan a GitHub repository."""
    try:
        import uuid
        from utils.cache import analysis_cache, metrics_cache, docs_cache

        repo_id = str(uuid.uuid4())[:8]
        github_url = str(request.github_url).rstrip("/")
        
        # Clear ALL cached data for ALL repos to prevent stale data when switching repos
        # This ensures a fresh start for each new repository ingestion
        analysis_cache.clear()
        metrics_cache.clear()
        docs_cache.clear()
        
        # Also clear any old repo data (keep only the last 5 repos to prevent memory bloat)
        if len(repo_cache) > 5:
            oldest_keys = sorted(repo_cache.keys())[:len(repo_cache) - 5]
            for key in oldest_keys:
                del repo_cache[key]
        
        result = ingest_repository(github_url, repo_id)
        repo_cache[repo_id] = result
        return {
            "repo_id": repo_id,
            "status": "ingested",
            "technologies": result["technologies"],
            "structure": result["structure"],
            "dependencies": result["dependencies"],
            "message": f"Repository analyzed: {result['structure']['total_files']} files, {result['structure']['total_lines']} lines of code",
        }
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.post("/ingest-local", response_model=RepoResponse)
async def ingest_local_repo(request: LocalRepoRequest):
    """Scan a local repository directory (no GitHub clone)."""
    import uuid
    from utils.cache import analysis_cache, docs_cache, metrics_cache

    repo_path = Path(request.local_path).expanduser().resolve()
    if not repo_path.is_dir():
        raise HTTPException(status_code=400, detail="local_path is not a directory")

    repo_id = str(uuid.uuid4())[:8]
    analysis_cache.clear()
    metrics_cache.clear()
    docs_cache.clear()

    structure, file_contents = scan_structure(str(repo_path))
    technologies = detect_technologies(str(repo_path), structure["files"])
    dependencies = parse_dependencies(str(repo_path))
    result = {
        "repo_id": repo_id,
        "repo_path": str(repo_path),
        "github_url": f"local://{repo_path.name}",
        "structure": structure,
        "technologies": technologies,
        "dependencies": dependencies,
        "file_contents": file_contents,
        "status": "ingested",
    }
    repo_cache[repo_id] = result
    return {
        "repo_id": repo_id,
        "status": "ingested",
        "technologies": technologies,
        "structure": structure,
        "dependencies": dependencies,
        "message": f"Local repository analyzed: {structure['total_files']} files, {structure['total_lines']} lines of code",
    }


@router.get("/{repo_id}/status")
async def get_repo_status(repo_id: str):
    if repo_id not in repo_cache:
        raise HTTPException(status_code=404, detail="Repository not found")
    return {"status": "ready", "repo_id": repo_id}
