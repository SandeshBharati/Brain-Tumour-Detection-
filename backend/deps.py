"""FastAPI dependencies: current user, role checks and CSRF protection.

Permissions are always checked here on the backend; the frontend only hides links.
The user's role and status are read from the database on every request, so a
deactivated user or a revoked doctor approval takes effect immediately.
"""

import secrets

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

import security
from database import get_db
from db_models import User

ACCESS_COOKIE = "access_token"
REFRESH_COOKIE = "refresh_token"
CSRF_COOKIE = "csrf_token"
CSRF_HEADER = "X-CSRF-Token"
UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


def verify_csrf(request: Request) -> None:
    """Double-submit check: on state-changing requests the X-CSRF-Token header must
    equal the csrf_token cookie. Another site can make the browser send cookies,
    but it cannot read the cookie to copy it into the header."""
    if request.method not in UNSAFE_METHODS:
        return
    cookie = request.cookies.get(CSRF_COOKIE)
    header = request.headers.get(CSRF_HEADER)
    if not cookie or not header or not secrets.compare_digest(cookie, header):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "CSRF token missing or invalid.")


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    claims = security.decode_token(request.cookies.get(ACCESS_COOKIE, ""), "access")
    if claims is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated.")
    user = db.get(User, int(claims["sub"]))
    if user is None or not user.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated.")
    if user.role == "doctor" and (
        user.doctor_profile is None or user.doctor_profile.verification_status != "approved"
    ):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Doctor account is not approved.")
    return user


def require_roles(*roles: str):
    """Dependency factory: allow only users whose role is in `roles`."""

    def checker(user: User = Depends(get_current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "You do not have permission for this action.")
        return user

    return checker


require_admin = require_roles("admin")
require_doctor = require_roles("doctor")  # approval is already checked in get_current_user
require_patient = require_roles("patient")
