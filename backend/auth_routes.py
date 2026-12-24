"""Authentication endpoints: CSRF token, registration, login, refresh, logout, me.

Tokens travel only in HttpOnly cookies:
  access_token   JWT, 15 min, sent to every path
  refresh_token  JWT, 7 days, sent only to /auth (refresh and logout); stored as a SHA-256 hash
  csrf_token     readable by the page; must be echoed in the X-CSRF-Token header
"""

import uuid
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

import config
import security
from audit import client_ip, log_action
from database import get_db
from db_models import Doctor, LoginAttempt, Patient, RefreshSession, User
from deps import ACCESS_COOKIE, CSRF_COOKIE, REFRESH_COOKIE, get_current_user, verify_csrf
from schemas import AuthResponse, DoctorRegister, LoginRequest, PatientRegister, UserResponse

router = APIRouter(prefix="/auth", tags=["auth"], dependencies=[Depends(verify_csrf)])


# ---------- cookie helpers ----------
def _cookie(response: Response, name: str, value: str, max_age: int, path: str = "/", http_only: bool = True):
    response.set_cookie(
        name, value, max_age=max_age, path=path, domain=config.COOKIE_DOMAIN,
        secure=config.COOKIE_SECURE, httponly=http_only, samesite=config.COOKIE_SAMESITE,
    )


def _set_csrf_cookie(response: Response) -> str:
    token = security.new_csrf_token()
    _cookie(response, CSRF_COOKIE, token, config.REFRESH_TOKEN_DAYS * 86400, http_only=False)
    return token


def _clear_auth_cookies(response: Response) -> None:
    for name, path in ((ACCESS_COOKIE, "/"), (REFRESH_COOKIE, "/auth"), (CSRF_COOKIE, "/")):
        response.delete_cookie(name, path=path, domain=config.COOKIE_DOMAIN,
                               secure=config.COOKIE_SECURE, samesite=config.COOKIE_SAMESITE)


def _start_session(db: Session, request: Request, response: Response, user: User, family_id: str) -> RefreshSession:
    """Create a refresh session and set the access, refresh and CSRF cookies."""
    refresh_token, expires = security.create_refresh_token(user.id, family_id)
    session = RefreshSession(
        user_id=user.id, token_hash=security.hash_token(refresh_token), family_id=family_id,
        expires_at=expires, ip=client_ip(request),
        user_agent=(request.headers.get("user-agent") or "")[:255],
    )
    db.add(session)
    db.flush()
    _cookie(response, ACCESS_COOKIE, security.create_access_token(user.id, user.role),
            config.ACCESS_TOKEN_MINUTES * 60)
    _cookie(response, REFRESH_COOKIE, refresh_token, config.REFRESH_TOKEN_DAYS * 86400, path="/auth")
    return session


def _revoke_family(db: Session, family_id: str) -> None:
    db.execute(
        update(RefreshSession)
        .where(RefreshSession.family_id == family_id, RefreshSession.revoked_at.is_(None))
        .values(revoked_at=security.now_utc())
    )


def _login_blocked_reason(user: User) -> str | None:
    if not user.is_active:
        return "This account has been deactivated."
    if user.role == "doctor":
        doctor_status = user.doctor_profile.verification_status if user.doctor_profile else "pending"
        if doctor_status == "pending":
            return "Your doctor account is awaiting admin approval."
        if doctor_status == "rejected":
            return "Your doctor registration was not approved."
    return None


# ---------- endpoints ----------
@router.get("/csrf")
def get_csrf_token(response: Response):
    """Call once when the app loads: sets the csrf_token cookie needed for POST requests."""
    return {"csrf_token": _set_csrf_cookie(response)}


def _create_user(db: Session, data, role: str) -> User:
    user = User(
        username=data.username, email=data.email, full_name=data.full_name,
        hashed_password=security.hash_password(data.password), role=role,
    )
    db.add(user)
    _save_or_conflict(db, db.flush)
    return user


def _save_or_conflict(db: Session, action) -> None:
    """Run flush/commit; a unique-constraint clash becomes 409 instead of a server error."""
    try:
        action()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT,
                            "Username, email or license number is already registered.") from None


def _commit_registration(db: Session) -> None:
    _save_or_conflict(db, db.commit)


@router.post("/register/patient", response_model=UserResponse, status_code=201)
def register_patient(data: PatientRegister, request: Request, db: Session = Depends(get_db)):
    user = _create_user(db, data, "patient")
    db.add(Patient(user_id=user.id, name=data.full_name, date_of_birth=data.date_of_birth,
                   gender=data.gender, phone=data.phone, email=data.email))
    log_action(db, request, "register_patient", user.id, "user", user.id)
    _commit_registration(db)
    return user


@router.post("/register/doctor", response_model=UserResponse, status_code=201)
def register_doctor(data: DoctorRegister, request: Request, db: Session = Depends(get_db)):
    """Creates a doctor account in 'pending' state; it can log in after admin approval."""
    user = _create_user(db, data, "doctor")
    db.add(Doctor(user_id=user.id, license_number=data.license_number,
                  specialization=data.specialization, phone=data.phone))
    log_action(db, request, "register_doctor", user.id, "user", user.id)
    _commit_registration(db)
    return user


@router.post("/login", response_model=AuthResponse)
def login(data: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    ip = client_ip(request)
    window_start = security.now_utc() - timedelta(minutes=config.LOGIN_WINDOW_MINUTES)

    # Rate limit: count failures for this email + IP in the window, since the last success.
    last_success = db.scalar(
        select(func.max(LoginAttempt.attempted_at)).where(
            LoginAttempt.email == data.email, LoginAttempt.ip == ip, LoginAttempt.success.is_(True))
    )
    since = max(window_start, last_success) if last_success else window_start
    failures = db.scalar(
        select(func.count()).select_from(LoginAttempt).where(
            LoginAttempt.email == data.email, LoginAttempt.ip == ip,
            LoginAttempt.success.is_(False), LoginAttempt.attempted_at > since)
    )
    if failures >= config.LOGIN_MAX_FAILURES:
        log_action(db, request, "login_blocked", details={"email": data.email})
        db.commit()
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS,
                            "Too many failed login attempts. Try again in 15 minutes.",
                            headers={"Retry-After": str(config.LOGIN_WINDOW_MINUTES * 60)})

    user = db.scalar(select(User).where(User.email == data.email))
    if not security.verify_password(data.password, user.hashed_password if user else None):
        db.add(LoginAttempt(email=data.email, ip=ip, success=False))
        log_action(db, request, "login_failed", user.id if user else None, details={"email": data.email})
        db.commit()
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Incorrect email or password.")

    reason = _login_blocked_reason(user)
    if reason:  # correct password, but the account may not sign in
        log_action(db, request, "login_denied", user.id, details={"reason": reason})
        db.commit()
        raise HTTPException(status.HTTP_403_FORBIDDEN, reason)

    db.add(LoginAttempt(email=data.email, ip=ip, success=True))
    user.last_login_at = security.now_utc()
    _start_session(db, request, response, user, family_id=str(uuid.uuid4()))
    log_action(db, request, "login", user.id)
    db.commit()
    return AuthResponse(user=UserResponse.model_validate(user), csrf_token=_set_csrf_cookie(response))


def _refresh_failed(response: Response, detail: str) -> HTTPException:
    _clear_auth_cookies(response)
    return HTTPException(status.HTTP_401_UNAUTHORIZED, detail)


@router.post("/refresh", response_model=AuthResponse)
def refresh(request: Request, response: Response, db: Session = Depends(get_db)):
    """Exchange the refresh token for new access and refresh tokens (rotation).

    Each refresh token works once. Presenting one that was already used means it
    may have been stolen, so every session from that login is revoked.
    """
    token = request.cookies.get(REFRESH_COOKIE, "")
    claims = security.decode_token(token, "refresh")
    if claims is None:
        raise _refresh_failed(response, "Session expired. Please log in again.")

    # FOR UPDATE: two refreshes with the same token are handled one after the other.
    session = db.scalar(
        select(RefreshSession).where(RefreshSession.token_hash == security.hash_token(token)).with_for_update()
    )
    if session is None:
        raise _refresh_failed(response, "Session expired. Please log in again.")

    if session.revoked_at is not None:
        if session.replaced_by_id is not None:  # already rotated: reuse detected
            _revoke_family(db, session.family_id)
            log_action(db, request, "refresh_token_reuse", session.user_id,
                       details={"family_id": session.family_id})
            db.commit()
        raise _refresh_failed(response, "Session expired. Please log in again.")

    user = db.get(User, session.user_id)
    if session.expires_at <= security.now_utc() or user is None or _login_blocked_reason(user):
        _revoke_family(db, session.family_id)
        db.commit()
        raise _refresh_failed(response, "Session expired. Please log in again.")

    new_session = _start_session(db, request, response, user, family_id=session.family_id)
    session.revoked_at = security.now_utc()
    session.replaced_by_id = new_session.id
    db.commit()
    csrf = request.cookies.get(CSRF_COOKIE) or _set_csrf_cookie(response)
    return AuthResponse(user=UserResponse.model_validate(user), csrf_token=csrf)


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    """Revoke this login's sessions and clear the cookies. Works even if the access token expired."""
    token = request.cookies.get(REFRESH_COOKIE, "")
    session = db.scalar(select(RefreshSession).where(RefreshSession.token_hash == security.hash_token(token))) if token else None
    if session is not None:
        _revoke_family(db, session.family_id)
        log_action(db, request, "logout", session.user_id)
        db.commit()
    _clear_auth_cookies(response)
    response.status_code = 204
    return response


@router.get("/me", response_model=UserResponse)
def me(user: User = Depends(get_current_user)):
    return user
