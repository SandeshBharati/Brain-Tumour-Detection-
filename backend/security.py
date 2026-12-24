"""Password hashing (Argon2id), JWT creation/verification and token helpers."""

import hashlib
import secrets
import uuid
from datetime import datetime, timedelta, timezone

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

import config

_hasher = PasswordHasher()  # argon2-cffi defaults to Argon2id with RFC 9106 parameters
# Used when the email is unknown, so a login takes the same time either way.
_DUMMY_HASH = _hasher.hash(secrets.token_urlsafe(16))


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, hashed: str | None) -> bool:
    try:
        return _hasher.verify(hashed or _DUMMY_HASH, password) and hashed is not None
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def _encode(claims: dict, lifetime: timedelta) -> tuple[str, datetime]:
    issued = now_utc()
    expires = issued + lifetime
    payload = {**claims, "iat": issued, "exp": expires, "jti": uuid.uuid4().hex}
    return jwt.encode(payload, config.JWT_SECRET_KEY, algorithm=config.JWT_ALGORITHM), expires


def create_access_token(user_id: int, role: str) -> str:
    token, _ = _encode(
        {"sub": str(user_id), "role": role, "type": "access"},
        timedelta(minutes=config.ACCESS_TOKEN_MINUTES),
    )
    return token


def create_refresh_token(user_id: int, family_id: str) -> tuple[str, datetime]:
    return _encode(
        {"sub": str(user_id), "fam": family_id, "type": "refresh"},
        timedelta(days=config.REFRESH_TOKEN_DAYS),
    )


def decode_token(token: str, expected_type: str) -> dict | None:
    """Return the claims if the token is valid, unexpired and of the expected type."""
    try:
        claims = jwt.decode(
            token,
            config.JWT_SECRET_KEY,
            algorithms=[config.JWT_ALGORITHM],
            options={"require": ["sub", "type", "exp", "iat", "jti"]},
        )
    except jwt.PyJWTError:
        return None
    return claims if claims.get("type") == expected_type else None


def hash_token(token: str) -> str:
    """Refresh tokens are stored only as SHA-256 hashes."""
    return hashlib.sha256(token.encode()).hexdigest()


def new_csrf_token() -> str:
    return secrets.token_urlsafe(32)
