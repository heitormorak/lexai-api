import logging
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from auth import verify_api_key
from db import get_db
from limiter import LAWYER_LIMIT, limiter
from models import Lawyer
from schemas.lawyer import LawyerCreate, LawyerListResponse, LawyerOut

logger = logging.getLogger("lexai-api")
router = APIRouter(tags=["lawyers"])


@router.get(
    "/lawyers",
    response_model=LawyerListResponse,
    summary="List verified employment lawyers",
)
@limiter.limit(";".join(LAWYER_LIMIT))
async def list_lawyers(
    request: Request,
    state: str | None = Query(None, max_length=2),
    language: str | None = Query(None, max_length=5),
    pro_bono: bool | None = Query(None),
    db: AsyncSession = Depends(get_db),
    _api_key: str = Depends(verify_api_key),
):
    logger.info("GET /lawyers state=%s pro_bono=%s", state, pro_bono)
    stmt = select(Lawyer).where(Lawyer.verified == True)  # noqa: E712

    if state:
        stmt = stmt.where(Lawyer.state == state.upper())
    if pro_bono is not None:
        stmt = stmt.where(Lawyer.pro_bono == pro_bono)
    stmt = stmt.order_by(Lawyer.tier.desc(), Lawyer.pro_bono.desc(), Lawyer.name)

    result = await db.execute(stmt)
    lawyers = result.scalars().all()

    if language:
        lawyers = [lw for lw in lawyers if language in (lw.languages or [])]

    return LawyerListResponse(total=len(lawyers), results=lawyers)


@router.get("/lawyers/{lawyer_id}", response_model=LawyerOut, summary="Get lawyer by ID")
@limiter.limit("30/minute")
async def get_lawyer(
    request: Request,
    lawyer_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _api_key: str = Depends(verify_api_key),
):
    logger.info("GET /lawyers/%s", lawyer_id)
    stmt = select(Lawyer).where(Lawyer.id == lawyer_id, Lawyer.verified == True)  # noqa: E712
    result = await db.execute(stmt)
    lawyer = result.scalar_one_or_none()
    if not lawyer:
        logger.warning("Lawyer 404 — not found: %s", lawyer_id)
        raise HTTPException(status_code=404, detail="Lawyer not found.")
    return lawyer


@router.post(
    "/lawyers",
    response_model=LawyerOut,
    status_code=201,
    summary="Register a lawyer (pending verification)",
)
@limiter.limit("10/minute")
async def create_lawyer(
    request: Request,
    data: LawyerCreate,
    db: AsyncSession = Depends(get_db),
    _api_key: str = Depends(verify_api_key),
):
    logger.info("POST /lawyers name=%s state=%s", data.name, data.state)
    lawyer = Lawyer(
        name=data.name,
        firm=data.firm,
        state=data.state.upper(),
        specialties=data.specialties,
        languages=data.languages,
        pro_bono=data.pro_bono,
        email=data.email,
        phone=data.phone,
        website=data.website,
        tier="free",
        verified=False,
    )
    db.add(lawyer)
    await db.commit()
    await db.refresh(lawyer)
    return lawyer
