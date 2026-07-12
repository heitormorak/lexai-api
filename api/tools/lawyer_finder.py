"""Tool: find free/pro bono legal assistance near the user's location."""
from __future__ import annotations
import json
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


TOOL_DEFINITION = {
    "name": "find_pro_bono_lawyers",
    "description": (
        "Find free or pro bono employment lawyers and legal aid organizations near the user. "
        "Call this when the user describes a specific legal situation (not just a general question) "
        "or explicitly asks for legal help. Always ask for their state first if not provided."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "state": {
                "type": "string",
                "description": "Two-letter US state abbreviation (e.g. 'CA', 'TX', 'NY').",
            },
            "language": {
                "type": "string",
                "description": "Preferred language: 'en' or 'es'.",
                "enum": ["en", "es"],
                "default": "en",
            },
            "pro_bono_only": {
                "type": "boolean",
                "description": "If true, return only pro bono / free services.",
                "default": True,
            },
        },
        "required": ["state"],
    },
}

# Static fallback organizations always available (national resources)
NATIONAL_RESOURCES = [
    {
        "name": "ABA Free Legal Answers",
        "type": "national",
        "url": "https://abafreelegalanswers.org",
        "description": "Free online legal advice from volunteer attorneys in your state.",
        "languages": ["en", "es"],
        "pro_bono": True,
    },
    {
        "name": "Legal Services Corporation (LSC) Find Legal Aid",
        "type": "national",
        "url": "https://www.lsc.gov/what-legal-aid/find-legal-aid",
        "description": "Federally funded legal aid offices by state.",
        "languages": ["en", "es"],
        "pro_bono": True,
    },
    {
        "name": "LawHelp.org",
        "type": "national",
        "url": "https://www.lawhelp.org",
        "description": "Free legal information and referrals to local legal aid.",
        "languages": ["en", "es"],
        "pro_bono": True,
    },
    {
        "name": "NELA — National Employment Law Project",
        "type": "national",
        "url": "https://www.nela.org/find-an-attorney",
        "description": "Directory of employment attorneys, many offering free consultations.",
        "languages": ["en"],
        "pro_bono": False,
    },
]


async def run(tool_input: dict, db: AsyncSession) -> str:
    state = tool_input["state"].upper()
    language = tool_input.get("language", "en")
    pro_bono_only = tool_input.get("pro_bono_only", True)

    # Query database for verified lawyers in this state
    sql = text("""
        SELECT name, firm, state, specialties, languages, pro_bono, website, email, tier
        FROM lawyers
        WHERE state = :state
          AND verified = true
          AND (:pro_bono_only = false OR pro_bono = true)
          AND languages::jsonb @> to_jsonb((:language)::text)
        ORDER BY
            CASE tier WHEN 'premium' THEN 0 WHEN 'pro' THEN 1 ELSE 2 END,
            pro_bono DESC
        LIMIT 3
    """)

    result = await db.execute(sql, {"state": state, "pro_bono_only": pro_bono_only, "language": language})
    rows = result.fetchall()

    lawyers = [
        {
            "name": r.name,
            "firm": r.firm,
            "state": r.state,
            "specialties": r.specialties,
            "languages": r.languages,
            "pro_bono": r.pro_bono,
            "website": r.website,
            "email": r.email,
            "tier": r.tier,
        }
        for r in rows
    ]

    # Always include national resources as fallback
    resources = NATIONAL_RESOURCES if not pro_bono_only else [r for r in NATIONAL_RESOURCES if r["pro_bono"]]

    return json.dumps({
        "state": state,
        "local_lawyers": lawyers,
        "national_resources": resources[:3],
        "pacer_note": (
            "For existing federal cases, you can look up court records for free at "
            "https://pacer.gov — create a free account and search by name or case number."
        ),
    })
