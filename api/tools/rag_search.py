"""Tool: search the RAG knowledge base for relevant US employment law."""
from __future__ import annotations
import json
from sqlalchemy.ext.asyncio import AsyncSession
from rag.retriever import retrieve, RetrievedChunk


TOOL_DEFINITION = {
    "name": "search_legal_sources",
    "description": (
        "Search the LexAI knowledge base of official US employment law sources "
        "(DOL, Cornell LII, EEOC). Always call this before answering any legal question. "
        "Returns excerpts with source citations. If no results are found above the "
        "similarity threshold, the knowledge base does not have relevant information."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "The legal question or topic to search for.",
            },
            "law_filter": {
                "type": "string",
                "description": (
                    "Optional: filter results to a specific law. "
                    "One of: FLSA, FMLA, Title VII, ADA, ADEA, NLRA, OSHA"
                ),
            },
            "top_k": {
                "type": "integer",
                "description": "Number of results to return (default 4, max 8).",
                "default": 4,
            },
        },
        "required": ["query"],
    },
}


async def run(tool_input: dict, db: AsyncSession) -> str:
    query = tool_input["query"]
    law_filter = tool_input.get("law_filter")
    top_k = min(int(tool_input.get("top_k", 4)), 8)

    chunks = await retrieve(query, db, top_k=top_k, law_filter=law_filter)

    if not chunks:
        return json.dumps({
            "found": False,
            "message": "No relevant information found in the knowledge base for this query.",
        })

    return json.dumps({
        "found": True,
        "results": [
            {
                "title": c.title,
                "law": c.law,
                "section": c.section,
                "source_url": c.source_url,
                "excerpt": c.content[:800],
                "similarity": round(c.similarity, 3),
            }
            for c in chunks
        ],
    })
