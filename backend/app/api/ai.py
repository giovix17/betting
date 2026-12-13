from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from pydantic import BaseModel, Field

from app.ai_provider import AIProviderError, analyze, provider_status
from app.database.db import get_db

router = APIRouter()


class AIAnalysisRequest(BaseModel):
    question: str = Field(min_length=5, max_length=1000)
    context: str = Field(min_length=30, max_length=12000)


@router.get("/status")
def get_ai_status(db: Session = Depends(get_db)):
    try:
        return provider_status(db)
    except AIProviderError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc))


@router.post("/analyze")
def analyze_context(request: AIAnalysisRequest, db: Session = Depends(get_db)):
    try:
        return analyze(request.question, request.context, db=db)
    except AIProviderError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc))
