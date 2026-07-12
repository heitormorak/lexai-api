"""CourtListener legal search (optional third-party AI semantic search)."""
from __future__ import annotations

import logging

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, Request

from auth import verify_api_key
from limiter import JURISPRUDENCE_LIMITS, limiter
from middleware.security import InjectionDetected, validate_user_text
from services.courtlistener_search import build_search_params, search_raw, simplify_opinion_results

logger = logging.getLogger("lexai-api")
router = APIRouter(prefix="/jurisprudencia", tags=["jurisprudencia"])


@router.get(
    "/search",
    summary="CourtListener — case law search",
    description="Search federal case law via CourtListener. Set semantic=true for AI-powered semantic search.",
)
@limiter.limit(";".join(JURISPRUDENCE_LIMITS))
async def search_jurisprudencia(
    request: Request,
    q: str = Query(..., min_length=1, max_length=2000, description="Search query."),
    cl_type: str = Query(
        "o",
        alias="type",
        pattern="^(o|r|rd|d|p|oa)$",
        description="o=opinions, r=dockets, d=dockets, p=judges, oa=audio.",
    ),
    order_by: str | None = Query(None, max_length=120),
    filed_after: str | None = Query(None, max_length=40),
    filed_before: str | None = Query(None, max_length=40),
    court: str | None = Query(None, max_length=80),
    stat_precedential: str | None = Query(None, pattern="^(on|off)$"),
    highlight: str | None = Query(None, pattern="^(on|off)$"),
    semantic: bool = Query(False, description="true = semantic search (opinions only)."),
    page_size: int = Query(20, ge=1, le=40),
    cursor: str | None = Query(None, max_length=2000),
    _api_key: str = Depends(verify_api_key),
):
    logger.info("GET /jurisprudencia/search q_len=%s semantic=%s", len(q), semantic)
    if semantic and cl_type != "o":
        raise HTTPException(
            status_code=400,
            detail="Semantic search (semantic=true) is only supported for type=o (opinions).",
        )
    try:
        q_clean = validate_user_text(q, max_length=2000, field="q")
    except InjectionDetected as exc:
        logger.warning("Jurisprudence rejected — injection: %s", exc.reason)
        raise HTTPException(status_code=400, detail=f"Query rejected: {exc.reason}") from exc

    params = build_search_params(
        q=q_clean,
        result_type=cl_type,
        order_by=order_by,
        filed_after=filed_after,
        filed_before=filed_before,
        court=court,
        stat_precedential=stat_precedential,
        highlight=highlight,
        semantic=semantic if semantic else None,
        page_size=page_size,
        cursor=cursor,
    )
    try:
        raw = await search_raw(params)
    except httpx.HTTPStatusError as exc:
        logger.error("CourtListener HTTP error: %s", exc.response.status_code)
        raise HTTPException(status_code=502, detail=f"CourtListener error: {exc.response.status_code}") from exc
    except httpx.HTTPError as exc:
        logger.error("CourtListener request failed: %s", exc)
        raise HTTPException(status_code=502, detail=f"CourtListener request failed: {exc}") from exc

    limit = min(page_size, 40)
    simplified = simplify_opinion_results(raw, limit)
    simplified["source"] = "CourtListener"
    simplified["type"] = cl_type
    logger.info("Jurisprudence search returned count=%s", simplified.get("count"))
    return simplified
