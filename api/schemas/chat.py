from __future__ import annotations
import uuid
from datetime import datetime
from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000)
    session_id: uuid.UUID | None = None
    state: str | None = Field(None, max_length=2, description="US state abbreviation, e.g. 'CA'")
    language: str = Field("en", pattern="^(en|es)$")


class SourceCitation(BaseModel):
    title: str
    law: str
    section: str
    url: str
    excerpt: str


class ChatResponse(BaseModel):
    consultation_id: uuid.UUID
    session_id: uuid.UUID
    answer: str
    sources: list[SourceCitation]
    language: str
    disclaimer: str = (
        "This is general legal information, not legal advice. "
        "For your specific situation, consult a licensed attorney."
    )
    lawyer_prompt: str | None = None


class FeedbackRequest(BaseModel):
    consultation_id: uuid.UUID
    was_helpful: bool
    feedback_text: str = Field("", max_length=2000)
