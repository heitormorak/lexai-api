from __future__ import annotations
import uuid
from datetime import datetime
from pydantic import BaseModel, EmailStr, Field


class LawyerCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=255)
    firm: str | None = None
    state: str = Field(..., min_length=2, max_length=2)
    specialties: list[str] = []
    languages: list[str] = ["en"]
    pro_bono: bool = False
    email: EmailStr
    phone: str | None = None
    website: str | None = None


class LawyerOut(BaseModel):
    id: uuid.UUID
    name: str
    firm: str | None
    state: str
    specialties: list[str]
    languages: list[str]
    pro_bono: bool
    email: str
    phone: str | None
    website: str | None
    tier: str
    verified: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class LawyerListResponse(BaseModel):
    total: int
    results: list[LawyerOut]
