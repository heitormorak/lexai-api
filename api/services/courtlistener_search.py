"""CourtListener Legal Search API (GET /api/rest/v4/search/) — shared client."""
from __future__ import annotations

from typing import Any

import httpx

from config import settings

COURTLISTENER_BASE = "https://www.courtlistener.com/api/rest/v4"

# Only pass these through to CourtListener (see https://www.courtlistener.com/help/api/rest/v4/search/).
ALLOWED_PARAM_KEYS = frozenset(
    {
        "q",
        "type",
        "order_by",
        "filed_after",
        "filed_before",
        "court",
        "stat_Precedential",
        "highlight",
        "semantic",
        "page_size",
        "cursor",
    }
)


def build_search_params(
    *,
    q: str,
    result_type: str = "o",
    order_by: str | None = None,
    filed_after: str | None = None,
    filed_before: str | None = None,
    court: str | None = None,
    stat_precedential: str | None = None,
    highlight: str | None = None,
    semantic: bool | None = None,
    page_size: int = 20,
    cursor: str | None = None,
) -> dict[str, Any]:
    params: dict[str, Any] = {
        "q": q,
        "type": result_type,
        "page_size": max(1, min(page_size, 40)),
    }
    if result_type == "o" and stat_precedential is None:
        params["stat_Precedential"] = "on"
    if order_by:
        params["order_by"] = order_by
    if filed_after:
        params["filed_after"] = filed_after
    if filed_before:
        params["filed_before"] = filed_before
    if court:
        params["court"] = court
    if stat_precedential in ("on", "off"):
        params["stat_Precedential"] = stat_precedential
    if highlight in ("on", "off"):
        params["highlight"] = highlight
    if semantic is True:
        params["semantic"] = "true"
    if cursor:
        params["cursor"] = cursor
    return params


async def search_raw(params: dict[str, Any]) -> dict[str, Any]:
    """Send whitelisted params to CourtListener. Caller must validate keys."""
    filtered = {k: v for k, v in params.items() if k in ALLOWED_PARAM_KEYS and v is not None}
    headers: dict[str, str] = {"User-Agent": "LexAI/1.0 (legal information platform)"}
    if settings.courtlistener_api_key:
        headers["Authorization"] = f"Token {settings.courtlistener_api_key}"

    async with httpx.AsyncClient(timeout=20.0) as client:
        resp = await client.get(f"{COURTLISTENER_BASE}/search/", params=filtered, headers=headers)
        resp.raise_for_status()
        return resp.json()


def simplify_opinion_results(raw: dict, limit: int) -> dict[str, Any]:
    rows = []
    for r in (raw.get("results") or [])[:limit]:
        rows.append(
            {
                "case_name": r.get("caseName", "Unknown"),
                "case_name_full": r.get("caseNameFull"),
                "court": r.get("court", "Unknown"),
                "court_id": r.get("court_id"),
                "date_filed": r.get("dateFiled", ""),
                "url": f"https://www.courtlistener.com{r.get('absolute_url', '')}",
                "citation": r.get("citation"),
                "status": r.get("status"),
                "snippet": (r.get("snippet") or "")[:500],
            }
        )
    return {
        "count": raw.get("count"),
        "next_cursor": _extract_cursor(raw.get("next")),
        "previous_cursor": _extract_cursor(raw.get("previous")),
        "results": rows,
    }


def _extract_cursor(next_url: str | None) -> str | None:
    if not next_url or "cursor=" not in next_url:
        return None
    try:
        from urllib.parse import urlparse, parse_qs

        qs = parse_qs(urlparse(next_url).query)
        c = qs.get("cursor", [None])[0]
        return c
    except Exception:  # noqa: BLE001
        return None
