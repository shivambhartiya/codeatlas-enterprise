from fastapi import APIRouter, HTTPException

from models.analysis import AskRequest

from .qa_engine import answer_engineering_question

router = APIRouter()


@router.post("/ask")
async def ask(request: AskRequest):
    try:
        return await answer_engineering_question(request.repo_id, request.question, request.chat_history)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
