"""Semantic search against the legal_chunks table using pgvector cosine similarity."""
from __future__ import annotations
from dataclasses import dataclass
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession
from rag.embedder import embed_one
from config import settings


@dataclass
class RetrievedChunk:
    id: str
    title: str
    law: str
    section: str
    source_url: str
    content: str
    similarity: float


async def retrieve(
    query: str,
    db: AsyncSession,
    top_k: int = 5,
    law_filter: str | None = None,
) -> list[RetrievedChunk]:
    """
    Embed query and return top_k chunks above the similarity threshold.
    Returns empty list if no results meet the threshold — agent must then
    decline to answer rather than hallucinate.
    """
    query_vector = embed_one(query)
    vector_str = "[" + ",".join(str(v) for v in query_vector) + "]"

    law_clause = "AND law = :law_filter" if law_filter else ""

    sql = text(f"""
        SELECT
            id::text,
            title,
            law,
            section,
            source_url,
            content,
            1 - (embedding <=> (:query_vector)::vector) AS similarity
        FROM legal_chunks
        WHERE 1 - (embedding <=> (:query_vector)::vector) >= :threshold
        {law_clause}
        ORDER BY embedding <=> (:query_vector)::vector
        LIMIT :top_k
    """)

    params: dict = {
        "query_vector": vector_str,
        "threshold": settings.rag_similarity_threshold,
        "top_k": top_k,
    }
    if law_filter:
        params["law_filter"] = law_filter

    result = await db.execute(sql, params)
    rows = result.fetchall()

    return [
        RetrievedChunk(
            id=row.id,
            title=row.title,
            law=row.law,
            section=row.section,
            source_url=row.source_url,
            content=row.content,
            similarity=float(row.similarity),
        )
        for row in rows
    ]
