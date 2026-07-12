import logging
import uuid

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from agents import employment
from auth import verify_api_key
from db import get_db
from limiter import CHAT_LIMITS, FEEDBACK_LIMIT, limiter
from middleware.security import InjectionDetected, validate_and_clean, validate_user_text
from models import Consultation, ConsultationRating
from schemas.chat import ChatRequest, ChatResponse, FeedbackRequest

logger = logging.getLogger("lexai-api")
router = APIRouter(tags=["AI — chat agent"])


@router.post(
    "/chat",
    response_model=ChatResponse,
    summary="Employment law Q&A agent (LLM + RAG)",
    description=(
        "Receives a question about US employment law, runs semantic search over indexed sources, "
        "and synthesizes a grounded answer using Claude. First AI service."
    ),
)
@limiter.limit(";".join(CHAT_LIMITS))
async def chat(
    request: Request,
    req: ChatRequest,
    db: AsyncSession = Depends(get_db),
    _api_key: str = Depends(verify_api_key),
):
    logger.info("POST /chat session=%s lang=%s", req.session_id, req.language)
    try:
        clean_message = validate_and_clean(req.message)
    except InjectionDetected as exc:
        logger.warning("Chat rejected — injection: %s", exc.reason)
        raise HTTPException(
            status_code=400,
            detail=f"Your message could not be processed: {exc.reason}. "
            "Please rephrase your question about US employment law.",
        ) from exc

    session_id = req.session_id or uuid.uuid4()

    try:
        result = await employment.run(
            message=clean_message,
            db=db,
            state_hint=req.state,
            language=req.language,
        )
    except Exception as exc:
        logger.error("Chat agent failed: %s", exc)
        raise HTTPException(status_code=502, detail="AI service temporarily unavailable.") from exc

    consultation = Consultation(
        session_id=session_id,
        question_text=clean_message,
        answer_text=result.answer,
        theme=result.theme,
        state_mentioned=result.state,
        language=result.language,
        sources_cited=[s.model_dump() for s in result.sources],
    )
    db.add(consultation)
    await db.commit()
    await db.refresh(consultation)

    logger.info("Chat completed consultation_id=%s theme=%s", consultation.id, result.theme)
    return ChatResponse(
        consultation_id=consultation.id,
        session_id=session_id,
        answer=result.answer,
        sources=result.sources,
        language=result.language,
        lawyer_prompt=result.lawyer_prompt,
    )


@router.post(
    "/feedback",
    status_code=204,
    summary="Submit consultation feedback",
    description="Rate whether a previous chat answer was helpful.",
)
@limiter.limit(";".join(FEEDBACK_LIMIT))
async def feedback(
    request: Request,
    req: FeedbackRequest,
    db: AsyncSession = Depends(get_db),
    _api_key: str = Depends(verify_api_key),
):
    logger.info("POST /feedback consultation_id=%s helpful=%s", req.consultation_id, req.was_helpful)
    try:
        validate_user_text(req.feedback_text or "", max_length=2000, field="feedback")
    except InjectionDetected as exc:
        logger.warning("Feedback rejected — injection: %s", exc.reason)
        raise HTTPException(
            status_code=400,
            detail=f"Feedback could not be saved: {exc.reason}",
        ) from exc

    stmt = select(Consultation).where(Consultation.id == req.consultation_id)
    row = await db.execute(stmt)
    consultation = row.scalar_one_or_none()

    if not consultation:
        logger.warning("Feedback 404 — consultation not found: %s", req.consultation_id)
        raise HTTPException(status_code=404, detail="Consultation not found.")

    existing = select(ConsultationRating).where(
        ConsultationRating.consultation_id == req.consultation_id
    )
    existing_row = await db.execute(existing)
    if existing_row.scalar_one_or_none():
        raise HTTPException(status_code=409, detail="Feedback already submitted.")

    rating = ConsultationRating(
        consultation_id=req.consultation_id,
        was_helpful=req.was_helpful,
        feedback_text=req.feedback_text,
    )
    db.add(rating)
    await db.commit()
    logger.info("Feedback saved for consultation_id=%s", req.consultation_id)
