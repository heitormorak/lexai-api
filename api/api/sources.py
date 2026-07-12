import logging

from fastapi import APIRouter, Depends, Request
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from auth import verify_api_key
from db import get_db
from limiter import limiter

logger = logging.getLogger("lexai-api")
router = APIRouter(tags=["sources"])


@router.get(
    "/sources",
    summary="List indexed legal sources",
    description="Transparency endpoint — shows which laws are indexed in the RAG knowledge base.",
)
@limiter.limit("30/minute")
async def list_sources(
    request: Request,
    db: AsyncSession = Depends(get_db),
    _api_key: str = Depends(verify_api_key),
):
    logger.info("GET /sources")
    result = await db.execute(text("""
        SELECT
            law,
            COUNT(*) AS chunk_count,
            MAX(last_scraped) AS last_updated,
            MIN(source_url) AS sample_url
        FROM legal_chunks
        GROUP BY law
        ORDER BY law
    """))
    rows = result.fetchall()

    return {
        "indexed_sources": [
            {
                "law": row.law,
                "chunk_count": row.chunk_count,
                "last_updated": row.last_updated.isoformat() if row.last_updated else None,
                "sample_url": row.sample_url,
            }
            for row in rows
        ],
        "official_sources": [
            {"name": "Department of Labor (DOL)", "url": "https://www.dol.gov"},
            {"name": "Cornell Law Legal Information Institute", "url": "https://www.law.cornell.edu"},
            {"name": "Equal Employment Opportunity Commission (EEOC)", "url": "https://www.eeoc.gov"},
            {"name": "CourtListener (case law)", "url": "https://www.courtlistener.com"},
        ],
    }
