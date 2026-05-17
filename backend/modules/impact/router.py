from fastapi import APIRouter, HTTPException

from models.risk import ImpactRequest

from .risk_engine import analyze_change_impact

router = APIRouter()


@router.post("/analyze")
async def analyze(request: ImpactRequest):
    try:
        return await analyze_change_impact(request.repo_id, request.target_file)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
