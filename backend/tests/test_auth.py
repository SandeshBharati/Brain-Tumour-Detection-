"""Stage 4 tests: registration, login, JWT cookies, refresh rotation, logout,
CSRF, rate limiting, role checks. All run against brain_tumor_test_db."""

from datetime import timedelta

import jwt
from sqlalchemy import select

import config
import security
from create_admin import create_admin
from database import SessionLocal
from db_models import AuditLog, Doctor, Patient, RefreshSession, User
from deps import require_admin, require_doctor

PASSWORD = "Str0ng-pass!"


# ---------- helpers ----------
def csrf(client) -> dict:
    return {"X-CSRF-Token": client.get("/auth/csrf").json()["csrf_token"]}


def register_patient(client, username="pat1", email="pat1@example.com"):
    return client.post("/auth/register/patient", headers=csrf(client), json={
        "username": username, "email": email, "password": PASSWORD, "full_name": "Test Patient",
        "date_of_birth": "1990-05-01", "gender": "female"})


def register_doctor(client, username="doc1", email="doc1@example.com", license_number="LIC-001"):
    return client.post("/auth/register/doctor", headers=csrf(client), json={
        "username": username, "email": email, "password": PASSWORD, "full_name": "Dr Test",
        "license_number": license_number, "specialization": "Neurology"})


def login(client, email, password=PASSWORD):
    return client.post("/auth/login", headers=csrf(client), json={"email": email, "password": password})


def set_cookies(response) -> dict:
    return {c.split("=", 1)[0]: c for c in response.headers.get_list("set-cookie")}


def set_doctor_status(email, status):
    with SessionLocal() as db:
        db.scalar(select(User).where(User.email == email)).doctor_profile.verification_status = status
        db.commit()


# ---------- password hashing ----------
def test_password_hashing_uses_argon2id():
    hashed = security.hash_password(PASSWORD)
    assert hashed.startswith("$argon2id$") and PASSWORD not in hashed
    assert security.verify_password(PASSWORD, hashed)
    assert not security.verify_password("wrong-password", hashed)
    assert not security.verify_password(PASSWORD, None)


# ---------- registration ----------
def test_register_patient_creates_linked_profile(client):
    r = register_patient(client)
    assert r.status_code == 201 and r.json()["role"] == "patient"
    assert "password" not in r.text and "hashed" not in r.text
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == "pat1@example.com"))
        assert user.hashed_password.startswith("$argon2id$")
        assert db.scalar(select(Patient).where(Patient.user_id == user.id)).gender == "female"


def test_duplicate_registration_rejected(client):
    assert register_patient(client).status_code == 201
    assert register_patient(client, username="other").status_code == 409  # same email
    assert register_patient(client, email="x@example.com").status_code == 409  # same username


def test_register_doctor_is_pending(client):
    r = register_doctor(client)
    assert r.status_code == 201 and r.json()["role"] == "doctor"
    with SessionLocal() as db:
        assert db.scalar(select(Doctor)).verification_status == "pending"


def test_no_admin_self_registration_route(client):
    r = client.post("/auth/register/admin", headers=csrf(client), json={})
    assert r.status_code in (404, 405)


def test_invalid_registration_data_rejected(client):
    r = client.post("/auth/register/patient", headers=csrf(client), json={
        "username": "p", "email": "not-an-email", "password": "short", "full_name": "",
        "date_of_birth": "1990-01-01", "gender": "M"})
    assert r.status_code == 422


# ---------- CSRF ----------
def test_post_without_csrf_header_rejected(client):
    client.get("/auth/csrf")  # cookie set, but header missing
    r = client.post("/auth/login", json={"email": "a@example.com", "password": PASSWORD})
    assert r.status_code == 403
    r = client.post("/auth/login", headers={"X-CSRF-Token": "forged"},
                    json={"email": "a@example.com", "password": PASSWORD})
    assert r.status_code == 403


# ---------- login, cookies, /me ----------
def test_login_sets_secure_cookies_and_no_tokens_in_body(client):
    register_patient(client)
    r = login(client, "PAT1@example.com")  # email is case-insensitive
    assert r.status_code == 200
    body = r.json()
    assert set(body) == {"user", "csrf_token"} and body["user"]["role"] == "patient"
    cookies = set_cookies(r)
    assert "HttpOnly" in cookies["access_token"] and "Path=/;" in cookies["access_token"]
    assert "HttpOnly" in cookies["refresh_token"] and "Path=/auth" in cookies["refresh_token"]
    assert "HttpOnly" not in cookies["csrf_token"]
    assert f"Max-Age={config.ACCESS_TOKEN_MINUTES * 60}" in cookies["access_token"]
    assert f"Max-Age={config.REFRESH_TOKEN_DAYS * 86400}" in cookies["refresh_token"]
    assert client.get("/auth/me").json()["email"] == "pat1@example.com"


def test_refresh_token_stored_only_as_hash(client):
    register_patient(client)
    r = login(client, "pat1@example.com")
    raw = client.cookies.get("refresh_token")
    with SessionLocal() as db:
        session = db.scalar(select(RefreshSession))
        assert session.token_hash == security.hash_token(raw) and raw not in session.token_hash


def test_wrong_password_and_unknown_email_same_response(client):
    register_patient(client)
    a = login(client, "pat1@example.com", "wrong-password")
    b = login(client, "nobody@example.com")
    assert a.status_code == b.status_code == 401 and a.json() == b.json()


def test_me_requires_authentication(client):
    assert client.get("/auth/me").status_code == 401


def test_expired_and_tampered_access_tokens_rejected(client):
    register_patient(client)
    login(client, "pat1@example.com")
    user_id = client.get("/auth/me").json()["id"]
    now = security.now_utc()
    expired = jwt.encode({"sub": str(user_id), "type": "access", "role": "patient", "jti": "x",
                          "iat": now - timedelta(minutes=30), "exp": now - timedelta(minutes=15)},
                         config.JWT_SECRET_KEY, algorithm="HS256")
    forged = jwt.encode({"sub": str(user_id), "type": "access", "role": "admin", "jti": "x",
                         "iat": now, "exp": now + timedelta(minutes=5)}, "x" * 40, algorithm="HS256")
    for token in (expired, forged):
        client.cookies.set("access_token", token)
        assert client.get("/auth/me").status_code == 401
    refresh_token = client.cookies.get("refresh_token")
    client.cookies.set("access_token", refresh_token)  # a refresh token is not an access token
    assert client.get("/auth/me").status_code == 401


# ---------- doctor approval and deactivation ----------
def test_pending_and_rejected_doctor_cannot_log_in(client):
    register_doctor(client)
    r = login(client, "doc1@example.com")
    assert r.status_code == 403 and "awaiting admin approval" in r.json()["detail"]
    set_doctor_status("doc1@example.com", "rejected")
    assert login(client, "doc1@example.com").status_code == 403
    set_doctor_status("doc1@example.com", "approved")
    assert login(client, "doc1@example.com").status_code == 200


def test_deactivated_or_unapproved_user_loses_access_immediately(client):
    register_doctor(client)
    set_doctor_status("doc1@example.com", "approved")
    login(client, "doc1@example.com")
    assert client.get("/auth/me").status_code == 200
    set_doctor_status("doc1@example.com", "pending")  # approval withdrawn: existing token stops working
    assert client.get("/auth/me").status_code == 403
    set_doctor_status("doc1@example.com", "approved")
    with SessionLocal() as db:
        db.scalar(select(User).where(User.email == "doc1@example.com")).is_active = False
        db.commit()
    assert client.get("/auth/me").status_code == 401
    assert login(client, "doc1@example.com").status_code == 403
    assert client.post("/auth/refresh", headers=csrf(client)).status_code == 401


# ---------- rate limiting ----------
def test_login_rate_limit_after_five_failures(client):
    register_patient(client)
    for _ in range(5):
        assert login(client, "pat1@example.com", "wrong-password").status_code == 401
    r = login(client, "pat1@example.com")  # even the correct password is blocked now
    assert r.status_code == 429 and r.headers["Retry-After"] == "900"
    with SessionLocal() as db:
        assert db.scalar(select(AuditLog).where(AuditLog.action == "login_blocked")) is not None


def test_rate_limit_is_per_email_and_ip(client):
    register_patient(client)
    register_patient(client, "pat2", "pat2@example.com")
    for _ in range(5):
        login(client, "pat1@example.com", "wrong-password")
    assert login(client, "pat2@example.com").status_code == 200  # other email unaffected


def test_successful_login_resets_failure_count(client):
    register_patient(client)
    for _ in range(4):
        login(client, "pat1@example.com", "wrong-password")
    assert login(client, "pat1@example.com").status_code == 200
    for _ in range(4):
        login(client, "pat1@example.com", "wrong-password")
    assert login(client, "pat1@example.com").status_code == 200


# ---------- refresh rotation and reuse detection ----------
def test_refresh_rotates_tokens(client):
    register_patient(client)
    login(client, "pat1@example.com")
    old = client.cookies.get("refresh_token")
    r = client.post("/auth/refresh", headers=csrf(client))
    assert r.status_code == 200
    new = client.cookies.get("refresh_token")
    assert new and new != old
    with SessionLocal() as db:
        old_session = db.scalar(select(RefreshSession).where(RefreshSession.token_hash == security.hash_token(old)))
        new_session = db.scalar(select(RefreshSession).where(RefreshSession.token_hash == security.hash_token(new)))
        assert old_session.revoked_at is not None and old_session.replaced_by_id == new_session.id
        assert new_session.family_id == old_session.family_id and new_session.revoked_at is None
    assert client.get("/auth/me").status_code == 200


def test_refresh_token_reuse_revokes_whole_family(client):
    register_patient(client)
    login(client, "pat1@example.com")
    stolen = client.cookies.get("refresh_token")
    client.post("/auth/refresh", headers=csrf(client))  # legitimate rotation
    current = client.cookies.get("refresh_token")

    client.cookies.set("refresh_token", stolen, path="/auth")  # attacker replays the old token
    assert client.post("/auth/refresh", headers=csrf(client)).status_code == 401

    client.cookies.set("refresh_token", current, path="/auth")  # the newer token is revoked too
    assert client.post("/auth/refresh", headers=csrf(client)).status_code == 401
    with SessionLocal() as db:
        assert all(s.revoked_at for s in db.scalars(select(RefreshSession)))
        assert db.scalar(select(AuditLog).where(AuditLog.action == "refresh_token_reuse")) is not None


def test_refresh_without_cookie_fails(client):
    assert client.post("/auth/refresh", headers=csrf(client)).status_code == 401


# ---------- logout ----------
def test_logout_revokes_session_and_clears_cookies(client):
    register_patient(client)
    login(client, "pat1@example.com")
    token = client.cookies.get("refresh_token")
    r = client.post("/auth/logout", headers=csrf(client))
    assert r.status_code == 204
    assert all('=""' in c or "Max-Age=0" in c for c in set_cookies(r).values())
    with SessionLocal() as db:
        assert db.scalar(select(RefreshSession)).revoked_at is not None
    client.cookies.set("refresh_token", token, path="/auth")  # replay after logout
    assert client.post("/auth/refresh", headers=csrf(client)).status_code == 401


# ---------- roles ----------
def test_role_dependencies(client):
    from main import app

    @app.get("/_test/admin-only")
    def _admin_only(user=__import__("fastapi").Depends(require_admin)):
        return {"ok": user.role}

    @app.get("/_test/doctor-only")
    def _doctor_only(user=__import__("fastapi").Depends(require_doctor)):
        return {"ok": user.role}

    create_admin("admin1", "admin1@example.com", "Admin", PASSWORD)
    register_patient(client)
    login(client, "pat1@example.com")
    assert client.get("/_test/admin-only").status_code == 403
    assert client.get("/_test/doctor-only").status_code == 403
    login(client, "admin1@example.com")
    assert client.get("/_test/admin-only").json() == {"ok": "admin"}
    assert client.get("/_test/doctor-only").status_code == 403



# ---------- Stage 7: token lifetime edge cases ----------
def test_expired_access_token_recovered_by_refresh(client):
    """What the frontend does on a 401: refresh, then retry."""
    register_patient(client)
    login(client, "pat1@example.com")
    user_id = client.get("/auth/me").json()["id"]
    now = security.now_utc()
    real = next(c for c in client.cookies.jar if c.name == "access_token")
    client.cookies.set("access_token", jwt.encode(  # overwrite it in place, as a browser would
        {"sub": str(user_id), "type": "access", "role": "patient", "jti": "x",
         "iat": now - timedelta(minutes=20), "exp": now - timedelta(minutes=5)},
        config.JWT_SECRET_KEY, algorithm="HS256"), domain=real.domain, path=real.path)
    assert client.get("/auth/me").status_code == 401
    assert client.post("/auth/refresh", headers=csrf(client)).status_code == 200
    assert client.get("/auth/me").json()["id"] == user_id


def test_expired_refresh_session_rejected(client):
    register_patient(client)
    login(client, "pat1@example.com")
    with SessionLocal() as db:
        db.scalar(select(RefreshSession)).expires_at = security.now_utc() - timedelta(seconds=1)
        db.commit()
    assert client.post("/auth/refresh", headers=csrf(client)).status_code == 401
