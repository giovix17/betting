from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.ai_provider import AIProviderError, analyze, provider_status

router = APIRouter()


class AIAnalysisRequest(BaseModel):
    question: str = Field(min_length=5, max_length=1000)
    context: str = Field(min_length=30, max_length=12000)


@router.get("/status")
def get_ai_status():
    return provider_status()


@router.post("/analyze")
def analyze_context(request: AIAnalysisRequest):
    try:
        return analyze(request.question, request.context)
    except AIProviderError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc))
