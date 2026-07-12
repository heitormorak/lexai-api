"""
Rate limiter shared across routers (slowapi, in-memory per instance).

External APIs (Anthropic, CourtListener) use **low** limits to reduce the risk of
provider throttling and account suspension. Limits are per client IP.

Storage: in-memory (fine for single-instance). For horizontal scaling use Redis:
  Limiter(key_func=..., storage_uri="redis://...")
"""
from slowapi import Limiter
from slowapi.util import get_remote_address

# headers_enabled is intentionally False: with it enabled, slowapi requires every
# @limiter.limit endpoint to declare a `response: Response` parameter, otherwise it
# raises 500 ("parameter `response` must be an instance of ...Response"). Rate-limit
# enforcement is unaffected; only the informational X-RateLimit-* headers are omitted.
limiter = Limiter(
    key_func=get_remote_address,
    default_limits=["80/minute"],
    headers_enabled=False,
)

# --- Paid / third-party HTTP on each request (keep strict) ---
# Anthropic + optional CourtListener tool calls from the chat agent
CHAT_LIMITS = ["4/minute", "18/hour", "45/day"]

# CourtListener Legal Search API (GET /search)
JURISPRUDENCE_LIMITS = ["5/minute", "20/hour", "60/day"]

# --- No third-party HTTP per request (Postgres only) ---
FEEDBACK_LIMIT = ["20/minute"]
LAWYER_LIMIT = ["30/minute"]
