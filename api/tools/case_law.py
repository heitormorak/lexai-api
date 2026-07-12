"""Tool: search CourtListener for federal case law relevant to the user's question."""
from __future__ import annotations
import json
import httpx

from services.courtlistener_search import build_search_params, search_raw, simplify_opinion_results


TOOL_DEFINITION = {
    "name": "search_case_law",
    "description": (
        "Search CourtListener for real federal court decisions relevant to a US employment law question. "
        "Use this to supplement knowledge base results with actual legal precedents. "
        "Returns case names, courts, dates, and direct links."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "Legal terms or scenario to search for in federal case law.",
            },
            "limit": {
                "type": "integer",
                "description": "Number of cases to return (default 3, max 5).",
                "default": 3,
            },
        },
        "required": ["query"],
    },
}


async def run(tool_input: dict) -> str:
    query = tool_input["query"]
    limit = min(int(tool_input.get("limit", 3)), 5)

    params = build_search_params(
        q=query,
        result_type="o",
        order_by="score desc",
        filed_after="2000-01-01",
        page_size=limit,
    )

    try:
        raw = await search_raw(params)
    except httpx.HTTPError as exc:
        return json.dumps({"found": False, "message": f"CourtListener request failed: {exc}"})

    simplified = simplify_opinion_results(raw, limit)
    rows = simplified.get("results") or []
    if not rows:
        return json.dumps({"found": False, "message": "No relevant cases found."})

    cases = [
        {
            "case_name": r.get("case_name", "Unknown"),
            "court": r.get("court", "Unknown"),
            "date_filed": r.get("date_filed", ""),
            "url": r.get("url", ""),
            "excerpt": (r.get("snippet") or "")[:400],
        }
        for r in rows[:limit]
    ]

    return json.dumps({"found": True, "cases": cases})
