from pydantic import BaseModel, Field


class LegalSearchRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=2000, description="Legal topic or question to search.")
    law_filter: str | None = Field(
        None,
        max_length=50,
        description="Optional filter: FLSA, FMLA, Title VII, ADA, NLRA, OSHA",
    )
    top_k: int = Field(5, ge=1, le=8, description="Number of results (max 8).")


class LegalSearchResult(BaseModel):
    title: str
    law: str
    section: str
    source_url: str
    excerpt: str
    similarity: float


class LegalSearchResponse(BaseModel):
    found: bool
    results: list[LegalSearchResult] = []
    message: str | None = None
