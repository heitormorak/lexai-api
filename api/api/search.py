"""Public semantic search over indexed US employment law sources (RAG)."""
import json
import logging

from fastapi import APIRouter, Body, Depends, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession

from auth import verify_api_key
from db import get_db
from limiter import limiter
from middleware.security import InjectionDetected, validate_user_text
from schemas.search import LegalSearchRequest, LegalSearchResponse, LegalSearchResult
from tools import rag_search

logger = logging.getLogger("lexai-api")

router = APIRouter(prefix="/search", tags=["AI — semantic search"])


@router.post(
    "/legal-sources",
    response_model=LegalSearchResponse,
    summary="Semantic search over employment law knowledge base",
    description=(
        "Embeds the query locally (sentence-transformers) and returns the most similar "
        "chunks from the indexed legal sources. Second AI service — distinct from the LLM chat agent."
    ),
)
@limiter.limit("30/minute")
async def search_legal_sources(
    request: Request,
    req: LegalSearchRequest = Body(...),
    db: AsyncSession = Depends(get_db),
    _api_key: str = Depends(verify_api_key),
):
    logger.info("POST /search/legal-sources query_len=%s law_filter=%s", len(req.query), req.law_filter)
    try:
        clean_query = validate_user_text(req.query, max_length=2000, field="query")
    except InjectionDetected as exc:
        logger.warning("Search rejected — injection: %s", exc.reason)
        raise HTTPException(status_code=400, detail=f"Query rejected: {exc.reason}") from exc

    raw = await rag_search.run(
        {"query": clean_query, "law_filter": req.law_filter, "top_k": req.top_k},
        db,
    )
    payload = json.loads(raw)

    if not payload.get("found"):
        logger.info("Search completed — no results above threshold")
        return LegalSearchResponse(found=False, message=payload.get("message"))

    results = [
        LegalSearchResult(
            title=r["title"],
            law=r["law"],
            section=r["section"],
            source_url=r["source_url"],
            excerpt=r["excerpt"],
            similarity=r["similarity"],
        )
        for r in payload["results"]
    ]
    logger.info("Search completed — %s result(s)", len(results))
    return LegalSearchResponse(found=True, results=results)
