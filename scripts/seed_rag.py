"""
Standalone seed for legal_chunks — no Django required.

Usage:
  docker compose exec fastapi python /scripts/seed_rag.py
  # or from api/ with DATABASE_URL set:
  python ../scripts/seed_rag.py
"""
from __future__ import annotations

import os
import sys
import uuid
from datetime import datetime, timezone

# Allow imports from api/ when run as /scripts/seed_rag.py (Docker: /app, local: ../api)
_API_CANDIDATES = [
    os.path.join(os.path.dirname(__file__), "..", "api"),
    "/app",
]
for _candidate in _API_CANDIDATES:
    _api_dir = os.path.abspath(_candidate)
    if os.path.isdir(_api_dir) and _api_dir not in sys.path:
        sys.path.insert(0, _api_dir)
        break

from sqlalchemy import create_engine, text  # noqa: E402

from rag.embedder import embed_one  # noqa: E402

DEMO_CHUNKS = [
    {
        "law": "FLSA",
        "section": "207",
        "title": "FLSA — Overtime pay",
        "source_url": "https://www.dol.gov/agencies/whd/flsa",
        "content": (
            "Under the Fair Labor Standards Act (FLSA), covered nonexempt employees must receive "
            "overtime pay at a rate of not less than one and one-half times their regular rate of pay "
            "for all hours worked over 40 in a workweek. Certain employees may be exempt from overtime "
            "if they meet specific salary and duties tests."
        ),
    },
    {
        "law": "FLSA",
        "section": "206",
        "title": "FLSA — Minimum wage",
        "source_url": "https://www.dol.gov/agencies/whd/flsa",
        "content": (
            "The federal minimum wage under the FLSA is $7.25 per hour for covered nonexempt employees. "
            "Employers must pay at least the federal minimum wage. Some states have higher minimum wages; "
            "when both apply, the employee is entitled to the higher rate."
        ),
    },
    {
        "law": "FMLA",
        "section": "2612",
        "title": "FMLA — Entitlement to leave",
        "source_url": "https://www.dol.gov/agencies/whd/fmla",
        "content": (
            "The Family and Medical Leave Act (FMLA) provides eligible employees up to 12 workweeks of "
            "unpaid, job-protected leave per year for specified family and medical reasons, including "
            "the birth of a child, adoption, serious health condition of the employee or family member, "
            "and certain military family leave."
        ),
    },
    {
        "law": "Title VII",
        "section": "2000e-2",
        "title": "Title VII — Unlawful employment practices",
        "source_url": "https://www.eeoc.gov/discrimination-type",
        "content": (
            "Title VII of the Civil Rights Act of 1964 makes it unlawful for employers to discriminate "
            "against any individual with respect to compensation, terms, or privileges of employment "
            "because of race, color, religion, sex, or national origin. Harassment based on these "
            "protected characteristics is also prohibited."
        ),
    },
    {
        "law": "ADA",
        "section": "12112",
        "title": "ADA — Discrimination",
        "source_url": "https://www.eeoc.gov/disability-discrimination",
        "content": (
            "The Americans with Disabilities Act (ADA) prohibits employers from discriminating against "
            "qualified individuals with disabilities in job application procedures, hiring, firing, "
            "advancement, compensation, and other terms of employment. Employers must provide reasonable "
            "accommodations unless doing so would cause undue hardship."
        ),
    },
    {
        "law": "NLRA",
        "section": "157",
        "title": "NLRA — Employee rights",
        "source_url": "https://www.nlrb.gov/",
        "content": (
            "Section 7 of the National Labor Relations Act gives employees the right to self-organization, "
            "to form or join labor organizations, to bargain collectively, and to engage in other "
            "concerted activities for mutual aid or protection. Employers may not interfere with these rights."
        ),
    },
    {
        "law": "OSHA",
        "section": "5(a)(1)",
        "title": "OSHA — General duty clause",
        "source_url": "https://www.osha.gov/",
        "content": (
            "Each employer shall furnish to each employee employment and a place of employment free from "
            "recognized hazards that are causing or are likely to cause death or serious physical harm. "
            "Employees have the right to report safety hazards without retaliation."
        ),
    },
    {
        "law": "FLSA",
        "section": "213",
        "title": "FLSA — Exemptions",
        "source_url": "https://www.dol.gov/agencies/whd/flsa",
        "content": (
            "Certain employees are exempt from FLSA minimum wage and overtime requirements if they meet "
            "tests for executive, administrative, professional, outside sales, and computer employee "
            "exemptions. Misclassification of employees as exempt is a common wage-and-hour violation."
        ),
    },
]


def get_sync_url() -> str:
    url = os.environ.get("DATABASE_URL", "postgresql+asyncpg://lexai:lexai_pass@localhost:5432/lexai")
    return url.replace("postgresql+asyncpg://", "postgresql://").replace("+asyncpg", "")


def ensure_table(engine) -> None:
    with engine.begin() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        conn.execute(text("""
            CREATE TABLE IF NOT EXISTS legal_chunks (
                id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                source_url VARCHAR(500) NOT NULL,
                law VARCHAR(50) NOT NULL,
                section VARCHAR(255) DEFAULT '',
                title VARCHAR(500) NOT NULL,
                content TEXT NOT NULL,
                embedding vector(384) NOT NULL,
                last_scraped TIMESTAMP DEFAULT NOW()
            )
        """))


def seed(*, flush: bool = False) -> int:
    engine = create_engine(get_sync_url())
    ensure_table(engine)
    now = datetime.now(timezone.utc)

    with engine.begin() as conn:
        if flush:
            conn.execute(text("DELETE FROM legal_chunks"))
            print("Cleared legal_chunks.")

        count_row = conn.execute(text("SELECT COUNT(*) FROM legal_chunks")).scalar()
        if count_row and count_row > 0 and not flush:
            print(f"legal_chunks already has {count_row} rows — skipping seed (use --flush to replace).")
            return 0

        inserted = 0
        for chunk in DEMO_CHUNKS:
            vector = embed_one(chunk["content"])
            vector_str = "[" + ",".join(str(v) for v in vector) + "]"
            conn.execute(
                text("""
                    INSERT INTO legal_chunks (id, source_url, law, section, title, content, embedding, last_scraped)
                    VALUES (:id, :source_url, :law, :section, :title, :content, CAST(:embedding AS vector), :last_scraped)
                """),
                {
                    "id": str(uuid.uuid4()),
                    "source_url": chunk["source_url"],
                    "law": chunk["law"],
                    "section": chunk["section"],
                    "title": chunk["title"],
                    "content": chunk["content"],
                    "embedding": vector_str,
                    "last_scraped": now,
                },
            )
            inserted += 1

    print(f"Seeded {inserted} legal_chunks with real embeddings.")
    return inserted


if __name__ == "__main__":
    flush_flag = "--flush" in sys.argv
    seed(flush=flush_flag)
