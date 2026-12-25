"""Settings read from environment variables (.env)."""

import os
from datetime import timedelta, timezone

from dotenv import load_dotenv

load_dotenv()


def _bool(name: str, default: bool) -> bool:
    return os.getenv(name, str(default)).strip().lower() in ("1", "true", "yes")


JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY", "")
if len(JWT_SECRET_KEY) < 32:
    raise RuntimeError("JWT_SECRET_KEY must be set in .env (at least 32 characters).")
JWT_ALGORITHM = "HS256"

ACCESS_TOKEN_MINUTES = int(os.getenv("ACCESS_TOKEN_MINUTES", "15"))
REFRESH_TOKEN_DAYS = int(os.getenv("REFRESH_TOKEN_DAYS", "7"))

# Cookies: COOKIE_SECURE=true in production (HTTPS). SameSite: lax, strict or none.
COOKIE_SECURE = _bool("COOKIE_SECURE", False)
COOKIE_SAMESITE = os.getenv("COOKIE_SAMESITE", "lax").lower()
COOKIE_DOMAIN = os.getenv("COOKIE_DOMAIN") or None
if COOKIE_SAMESITE == "none" and not COOKIE_SECURE:
    raise RuntimeError("COOKIE_SAMESITE=none requires COOKIE_SECURE=true.")

CORS_ORIGINS = [o.strip() for o in os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",") if o.strip()]

# Login rate limit: this many failures per email + IP within the window blocks further tries.
LOGIN_MAX_FAILURES = 5
LOGIN_WINDOW_MINUTES = 15

# Used for dates in PDF reports and for daily totals. Nepal has no daylight saving.
NEPAL_TIME = timezone(timedelta(hours=5, minutes=45))
