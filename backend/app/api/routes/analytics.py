from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from backend.app.services import datasets
from backend.app.services.ai import AIAnalysisError, AIConfigurationError, analyze

router = APIRouter()


class AnalysisRequest(BaseModel):
    dataset_id: str
    question: str = Field(min_length=1, max_length=4000)


@router.post("/ask")
def ask_question(request: AnalysisRequest):
    try:
        _, frame = datasets.get_dataset(request.dataset_id)
    except datasets.DatasetNotFoundError as exc:
        raise HTTPException(404, "数据集不存在或已过期。") from exc
    try:
        return analyze(frame, request.question)
    except AIConfigurationError as exc:
        raise HTTPException(503, str(exc)) from exc
    except AIAnalysisError as exc:
        raise HTTPException(502, str(exc)) from exc
