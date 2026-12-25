"""Stage 5 tests: admin management, assignments, data isolation, MRI upload
permissions, protected images, medical reports, dashboards and audit logs."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError

from create_admin import create_admin
from database import SessionLocal, engine
from db_models import Doctor, Patient, User

PASSWORD = "Str0ng-pass!"
JPEG = b"\xff\xd8\xff\xe0fake-jpeg-bytes"


class Actor:
    """One logged-in user with their own cookie jar and CSRF token."""

    def __init__(self, email: str | None = None):
        from main import app
        self.c = TestClient(app)
        self.csrf = self.c.get("/auth/csrf").json()["csrf_token"]
        if email:
            r = self.post("/auth/login", json={"email": email, "password": PASSWORD})
            assert r.status_code == 200, r.text
            self.csrf = r.json()["csrf_token"]  # login issues a new CSRF token

    def get(self, url, **kw):
        return self.c.get(url, **kw)

    def post(self, url, **kw):
        return self.c.post(url, headers={"X-CSRF-Token": self.csrf}, **kw)

    def patch(self, url, **kw):
        return self.c.patch(url, headers={"X-CSRF-Token": self.csrf}, **kw)

    def delete(self, url, **kw):
        return self.c.delete(url, headers={"X-CSRF-Token": self.csrf}, **kw)

    def upload(self, patient_id=None, name="scan.jpg", data=JPEG):
        form = {} if patient_id is None else {"patient_id": str(patient_id)}
        return self.post("/predict", files={"file": (name, data, "image/jpeg")}, data=form)


def register_patient(username):
    r = Actor().post("/auth/register/patient", json={
        "username": username, "email": f"{username}@example.com", "password": PASSWORD,
        "full_name": username.title(), "date_of_birth": "1985-03-02", "gender": "male"})
    assert r.status_code == 201, r.text
    with SessionLocal() as db:
        return db.scalar(select(Patient).where(Patient.user_id == r.json()["id"])).id


def register_doctor(username):
    r = Actor().post("/auth/register/doctor", json={
        "username": username, "email": f"{username}@example.com", "password": PASSWORD,
        "full_name": f"Dr {username.title()}", "license_number": f"LIC-{username}"})
    assert r.status_code == 201, r.text
    with SessionLocal() as db:
        return db.scalar(select(Doctor).where(Doctor.user_id == r.json()["id"])).id


@pytest.fixture
def world(client):
    """admin, approved doctors A/B/C, patients P1/P2 with accounts, P1 assigned to A and C."""
    create_admin("admin", "admin@example.com", "Admin", PASSWORD)
    admin = Actor("admin@example.com")
    w = {"admin": admin, "p1": register_patient("pat1"), "p2": register_patient("pat2")}
    for name in ("doca", "docb", "docc"):
        w[name] = register_doctor(name)
        assert admin.post(f"/admin/doctors/{w[name]}/approve").status_code == 200
    for doc in ("doca", "docc"):
        assert admin.post("/admin/assignments", json={"doctor_id": w[doc], "patient_id": w["p1"]}).status_code == 201
    for name in ("doca", "docb", "docc"):
        w[f"{name}_id"] = w[name]
        w[name] = Actor(f"{name}@example.com")
    w["pat1"], w["pat2"] = Actor("pat1@example.com"), Actor("pat2@example.com")
    return w


# ---------- admin: doctors ----------
def test_non_admins_cannot_use_admin_endpoints(world):
    for who in ("doca", "pat1"):
        assert world[who].get("/admin/stats").status_code == 403
        assert world[who].post("/admin/assignments", json={"doctor_id": 1, "patient_id": 1}).status_code == 403
    assert Actor().get("/admin/stats").status_code == 401


def test_admin_stats(world):
    s = world["admin"].get("/admin/stats").json()
    assert (s["doctors_total"], s["doctors_active"], s["doctors_pending"], s["patients_total"]) == (3, 3, 0, 2)
    assert s["recent_activity"] and s["recent_activity"][0]["action"] == "login"


def test_doctor_verification_flow(world):
    new_id = register_doctor("newdoc")
    pending = world["admin"].get("/admin/doctors", params={"verification_status": "pending"}).json()
    assert [d["id"] for d in pending] == [new_id]
    new = Actor()
    assert new.post("/auth/login", json={"email": "newdoc@example.com", "password": PASSWORD}).status_code == 403
    assert world["admin"].post(f"/admin/doctors/{new_id}/approve").json()["verification_status"] == "approved"
    assert new.post("/auth/login", json={"email": "newdoc@example.com", "password": PASSWORD}).status_code == 200
    assert world["admin"].post(f"/admin/doctors/{new_id}/reject").status_code == 200
    assert new.get("/auth/me").status_code == 403  # approval withdrawn: access ends at once
    assert world["admin"].post("/admin/doctors/9999/approve").status_code == 404


def test_admin_creates_approved_doctor(world):
    r = world["admin"].post("/admin/doctors", json={
        "username": "made", "email": "made@example.com", "password": PASSWORD, "full_name": "Dr Made",
        "license_number": "LIC-made"})
    assert r.status_code == 201 and r.json()["verification_status"] == "approved"
    assert world["admin"].post("/admin/doctors", json={
        "username": "made2", "email": "made2@example.com", "password": PASSWORD, "full_name": "X",
        "license_number": "LIC-made"}).status_code == 409


def test_deactivate_and_activate_doctor(world):
    with SessionLocal() as db:
        user_id = db.scalar(select(User.id).where(User.username == "doca"))
    assert world["admin"].post(f"/admin/users/{user_id}/deactivate").json()["is_active"] is False
    assert world["doca"].get("/patients").status_code == 401
    assert world["doca"].post("/auth/refresh").status_code == 401  # sessions revoked
    s = world["admin"].get("/admin/stats").json()
    assert (s["doctors_active"], s["doctors_inactive"]) == (2, 1)
    world["admin"].post(f"/admin/users/{user_id}/activate")
    assert Actor("doca@example.com").get("/patients").status_code == 200
    with SessionLocal() as db:
        admin_id = db.scalar(select(User.id).where(User.username == "admin"))
    assert world["admin"].post(f"/admin/users/{admin_id}/deactivate").status_code == 404


# ---------- admin: patients and assignments ----------
def test_admin_creates_and_updates_patient(world):
    r = world["admin"].post("/admin/patients", json={
        "name": "Walk In", "date_of_birth": "1970-01-01", "gender": "other", "patient_code": "P-0001"})
    assert r.status_code == 201 and r.json()["user_id"] is None
    pid = r.json()["id"]
    assert world["admin"].patch(f"/admin/patients/{pid}", json={"phone": "9812345678"}).json()["phone"] == "9812345678"
    assert world["admin"].patch(f"/admin/patients/{world['p1']}", json={"patient_code": "P-0001"}).status_code == 409
    assert len(world["admin"].get("/patients").json()) == 3


def test_assignment_rules(world):
    admin = world["admin"]
    dup = admin.post("/admin/assignments", json={"doctor_id": world["doca_id"], "patient_id": world["p1"]})
    assert dup.status_code == 409
    pending = register_doctor("pend")
    assert admin.post("/admin/assignments", json={"doctor_id": pending, "patient_id": world["p1"]}).status_code == 400
    assert admin.post("/admin/assignments", json={"doctor_id": world["docb_id"], "patient_id": 9999}).status_code == 404
    assignments = admin.get("/admin/assignments", params={"doctor_id": world["doca_id"]}).json()
    assert len(assignments) == 1
    assert world["doca"].get(f"/patients/{world['p1']}").status_code == 200
    assert admin.delete(f"/admin/assignments/{assignments[0]['id']}").status_code == 204
    assert world["doca"].get(f"/patients/{world['p1']}").status_code == 404  # access ends with assignment


# ---------- data isolation ----------
def test_patient_sees_only_self(world):
    pat1 = world["pat1"]
    assert [p["id"] for p in pat1.get("/patients").json()] == [world["p1"]]
    assert pat1.get("/patients/me").json()["id"] == world["p1"]
    assert pat1.get(f"/patients/{world['p2']}").status_code == 404
    assert pat1.get(f"/patients/{world['p2']}/predictions").status_code == 404


def test_doctor_sees_only_assigned_patients(world):
    assert [p["id"] for p in world["doca"].get("/patients").json()] == [world["p1"]]
    assert world["doca"].get(f"/patients/{world['p2']}").status_code == 404
    assert world["docb"].get("/patients").json() == []
    assert world["docb"].get(f"/patients/{world['p1']}").status_code == 404


def test_patient_search_is_scoped(world):
    assert len(world["admin"].get("/patients", params={"q": "pat"}).json()) == 2
    assert [p["name"] for p in world["doca"].get("/patients", params={"q": "pat"}).json()] == ["Pat1"]


def test_patient_updates_own_profile_only_allowed_fields(world):
    r = world["pat1"].patch("/patients/me", json={"phone": "9801112222", "gender": "female"})
    assert r.status_code == 200 and r.json()["phone"] == "9801112222" and r.json()["gender"] == "male"
    assert world["doca"].patch("/patients/me", json={"phone": "1"}).status_code == 403


# ---------- MRI upload permissions ----------
def test_patient_uploads_own_mri(world):
    r = world["pat1"].upload()
    assert r.status_code == 200
    body = r.json()
    assert body["patient_id"] == world["p1"] and body["predicted_class"] == "glioma"
    assert "not a confirmed medical diagnosis" in body["disclaimer"]
    assert world["pat1"].upload(patient_id=world["p2"]).status_code == 404


def test_doctor_uploads_only_for_assigned_patient(world):
    assert world["doca"].upload(patient_id=world["p1"]).status_code == 200
    assert world["doca"].upload(patient_id=world["p2"]).status_code == 404
    assert world["doca"].upload().status_code == 400
    assert world["docb"].upload(patient_id=world["p1"]).status_code == 404


def test_admin_and_anonymous_cannot_upload(world):
    assert world["admin"].upload(patient_id=world["p1"]).status_code == 403
    assert Actor().upload(patient_id=world["p1"]).status_code == 401


def test_upload_validation_and_csrf(world):
    assert world["pat1"].upload(name="scan.gif").status_code == 400
    assert world["pat1"].upload(data=b"x" * (10 * 1024 * 1024 + 1)).status_code == 413
    r = world["pat1"].c.post("/predict", files={"file": ("scan.jpg", JPEG, "image/jpeg")})  # no CSRF header
    assert r.status_code == 403


# ---------- predictions and images ----------
def test_prediction_and_image_isolation(world):
    pid = world["pat1"].upload().json()["id"]
    image = world["pat1"].get(f"/predictions/{pid}/image")
    assert image.status_code == 200 and image.content == JPEG
    assert world["doca"].get(f"/predictions/{pid}/image").status_code == 200
    assert world["admin"].get(f"/predictions/{pid}").status_code == 200
    for who in ("pat2", "docb"):
        assert world[who].get(f"/predictions/{pid}").status_code == 404
        assert world[who].get(f"/predictions/{pid}/image").status_code == 404
        assert world[who].get("/predictions").json() == []
    assert Actor().get(f"/predictions/{pid}/image").status_code == 401
    stored = world["pat1"].get(f"/predictions/{pid}").json()["stored_filename"]
    assert Actor().get(f"/uploads/{stored}").status_code == 404  # no public static folder


def test_prediction_requires_patient_and_uploader_in_database(world):
    with pytest.raises(IntegrityError):
        with engine.begin() as c:
            c.execute(text("insert into predictions (original_filename, stored_filename, predicted_class, "
                           "confidence, probabilities) values ('a.jpg', 'x.jpg', 'glioma', 0.9, '{}')"))


# ---------- medical reports ----------
def test_report_lifecycle_and_permissions(world):
    pred = world["pat1"].upload().json()["id"]
    body = {"prediction_id": pred, "observations": "Mass in left lobe", "diagnosis_notes": "Consistent with AI",
            "recommendations": "Refer to neurosurgery"}
    r = world["doca"].post("/reports", json=body)
    assert r.status_code == 201 and r.json()["status"] == "draft" and r.json()["doctor_name"] == "Dr Doca"
    assert r.json()["doctor_user_id"] == world["doca"].get("/auth/me").json()["id"]
    rid = r.json()["id"]
    assert world["doca"].post("/reports", json=body).status_code == 409  # one report per prediction
    assert world["docb"].post("/reports", json=body).status_code == 404  # not assigned
    assert world["pat1"].post("/reports", json=body).status_code == 403
    assert world["admin"].post("/reports", json=body).status_code == 403

    # drafts are hidden from the patient
    assert world["pat1"].get(f"/reports/{rid}").status_code == 404
    assert world["pat1"].get("/reports").json() == []
    assert world["doca"].patch(f"/reports/{rid}", json={"status": "final"}).json()["status"] == "final"
    assert world["pat1"].get(f"/reports/{rid}").json()["observations"] == "Mass in left lobe"

    # nobody but the author can change it
    assert world["pat1"].patch(f"/reports/{rid}", json={"observations": "x"}).status_code == 403
    assert world["admin"].patch(f"/reports/{rid}", json={"observations": "x"}).status_code == 403
    assert world["docc"].get(f"/reports/{rid}").status_code == 200  # co-assigned doctor can read
    assert world["docc"].patch(f"/reports/{rid}", json={"observations": "x"}).status_code == 403
    assert world["docb"].get(f"/reports/{rid}").status_code == 404
    assert world["pat2"].get(f"/reports/{rid}").status_code == 404
    assert world["admin"].get(f"/reports/{rid}").status_code == 200
    assert world["doca"].get(f"/reports/{rid}").json()["observations"] == "Mass in left lobe"


# ---------- dashboards and audit ----------
def test_doctor_dashboard(world):
    preds = [world["pat1"].upload().json()["id"] for _ in range(3)]
    world["pat2"].upload()  # not assigned: must not be counted
    world["doca"].post("/reports", json={"prediction_id": preds[0], "status": "final"})
    world["doca"].post("/reports", json={"prediction_id": preds[1]})  # draft
    d = world["doca"].get("/doctor/dashboard").json()
    assert (d["assigned_patients"], d["pending_reports"], d["completed_reports"]) == (1, 2, 1)
    assert {p["id"] for p in d["recent_predictions"]} == set(preds)
    assert world["pat1"].get("/doctor/dashboard").status_code == 403


def test_audit_logs(world):
    world["pat1"].upload()
    mine = world["pat1"].get("/audit-logs/me").json()
    assert {e["action"] for e in mine} >= {"login", "create_prediction"}
    with SessionLocal() as db:
        pat1_user = db.scalar(select(User.id).where(User.username == "pat1"))
    assert all(e["user_id"] == pat1_user for e in mine)
    admin_view = world["admin"].get("/admin/audit-logs", params={"action": "assign_patient"}).json()
    assert len(admin_view) == 2


# ---------- Stage 7: integration edge cases ----------
def test_deactivated_patient_cannot_upload_or_read(world):
    with SessionLocal() as db:
        uid = db.scalar(select(User.id).where(User.username == "pat1"))
    world["admin"].post(f"/admin/users/{uid}/deactivate")
    assert world["pat1"].upload().status_code == 401
    assert world["pat1"].get("/predictions").status_code == 401


def test_unassigned_doctor_cannot_upload_or_report(world):
    pred = world["pat1"].upload().json()["id"]
    aid = world["admin"].get("/admin/assignments", params={"doctor_id": world["doca_id"]}).json()[0]["id"]
    world["admin"].delete(f"/admin/assignments/{aid}")
    assert world["doca"].upload(patient_id=world["p1"]).status_code == 404
    assert world["doca"].post("/reports", json={"prediction_id": pred}).status_code == 404
    assert world["doca"].get("/doctor/dashboard").json()["assigned_patients"] == 0


def test_doctor_filters_draft_reports(world):
    preds = [world["pat1"].upload().json()["id"] for _ in range(2)]
    world["doca"].post("/reports", json={"prediction_id": preds[0]})
    world["doca"].post("/reports", json={"prediction_id": preds[1], "status": "final"})
    drafts = world["doca"].get("/reports", params={"report_status": "draft"}).json()
    assert [r["prediction_id"] for r in drafts] == [preds[0]]


# ---------- Nepali mobile number validation ----------
@pytest.mark.parametrize("phone,ok", [("9812345678", True), ("9712345678", True), ("9612345678", False),
                                      ("981234567", False), ("98123456789", False), ("98-1234567", False)])
def test_patient_phone_must_be_nepali_mobile(client, phone, ok):
    r = Actor().post("/auth/register/patient", json={
        "username": "phone1", "email": "phone1@example.com", "password": PASSWORD, "full_name": "Phone Test",
        "date_of_birth": "1990-01-01", "gender": "male", "phone": phone})
    assert r.status_code == (201 if ok else 422)


def test_phone_rule_applies_to_profile_and_admin_edits(world):
    assert world["pat1"].patch("/patients/me", json={"phone": "12345"}).status_code == 422
    assert world["pat1"].patch("/patients/me", json={"phone": "9801234567"}).json()["phone"] == "9801234567"
    assert world["admin"].patch(f"/admin/patients/{world['p1']}", json={"phone": "0123456789"}).status_code == 422
    assert world["admin"].post("/admin/patients", json={"name": "X", "date_of_birth": "1970-01-01",
                                                        "gender": "other", "phone": "9912345678"}).status_code == 422


@pytest.mark.parametrize("phone,ok", [("9812345678", True), ("98123456789", False), ("9612345678", False)])
def test_doctor_phone_must_be_nepali_mobile(client, phone, ok):
    r = Actor().post("/auth/register/doctor", json={
        "username": "docphone", "email": "docphone@example.com", "password": PASSWORD,
        "full_name": "Dr Phone", "license_number": "LIC-PHONE", "phone": phone})
    assert r.status_code == (201 if ok else 422)


# ---------- report PDF and finalisation date ----------
def _report(world, **fields):
    pred = world["doca"].upload(world["p1"]).json()["id"]
    return world["doca"].post("/reports", json={"prediction_id": pred, **fields}).json()


def test_pdf_access_rules(world):
    url = f"/reports/{_report(world)['id']}/pdf"
    assert world["pat1"].get(url).status_code == 404  # drafts are hidden from patients
    assert world["doca"].get(url).status_code == 409
    assert world["doca"].patch(url[:-4], json={"status": "final"}).status_code == 200
    r = world["pat1"].get(url)
    assert r.status_code == 200 and r.content.startswith(b"%PDF")
    assert r.headers["content-type"] == "application/pdf" and "attachment" in r.headers["content-disposition"]
    assert r.headers["cache-control"] == "private, no-store"
    for who, code in (("pat2", 404), ("docb", 404), ("doca", 200), ("docc", 200), ("admin", 200)):
        assert world[who].get(url).status_code == code, who
    assert Actor().get(url).status_code == 401
    world["doca"].patch(url[:-4], json={"status": "draft"})  # reopened: no longer downloadable
    assert world["pat1"].get(url).status_code == 404


def test_pdf_contents_and_markup_is_escaped(world, monkeypatch):
    monkeypatch.setattr("reportlab.rl_config.pageCompression", 0)  # keep the text readable
    rep = _report(world, status="final", observations="<b>ObsText <img src='http://x/y.png'/>",
                  diagnosis_notes="DiagText", recommendations="RecText\n" + "long " * 1900)
    r = world["pat1"].get(f"/reports/{rep['id']}/pdf")
    assert r.status_code == 200
    for expected in (b"Pat1", b"02 Mar 1985", b"Glioma", b"90.00%", b"Dr Doca", b"Finalized on", b"Prediction date",
                     b"ObsText", b"img src='http", b"DiagText", b"RecText", b"Page 2"):
        assert expected in r.content, expected


def test_finalized_at_tracks_status(world):
    rep = _report(world)
    url = f"/reports/{rep['id']}"
    assert rep["finalized_at"] is None
    first = world["doca"].patch(url, json={"status": "final"}).json()["finalized_at"]
    assert first
    edited = world["doca"].patch(url, json={"observations": "edited", "status": "final"}).json()
    assert edited["finalized_at"] == first and edited["updated_at"] > first  # edits keep the date
    assert world["doca"].patch(url, json={"status": "draft"}).json()["finalized_at"] is None
    assert _report(world, status="final")["finalized_at"]


# ---------- doctor analytics ----------
def _set_prediction(prediction_id, cls, when):
    with engine.begin() as c:
        c.execute(text("UPDATE predictions SET predicted_class=:c, created_at=:w WHERE id=:i"),
                  {"c": cls, "w": when, "i": prediction_id})


def test_dashboard_counts_and_recent_patients(world):
    preds = [world["doca"].upload(world["p1"]).json()["id"] for _ in range(4)]
    world["pat2"].upload()  # not assigned to doctor A
    world["doca"].post("/reports", json={"prediction_id": preds[0], "status": "final"})
    world["docc"].post("/reports", json={"prediction_id": preds[1]})  # a co-assigned doctor's draft counts too
    d = world["doca"].get("/doctor/dashboard").json()
    assert (d["assigned_patients"], d["total_predictions"], d["pending_review"], d["draft_reports"],
            d["pending_reports"], d["completed_reports"]) == (1, 4, 2, 1, 3, 1)
    assert [(p["id"], p["pending_review"], p["draft_reports"], p["final_reports"]) for p in d["recent_patients"]] \
        == [(world["p1"], 2, 1, 1)]
    empty = world["docb"].get("/doctor/dashboard").json()  # no assigned patients
    assert (empty["assigned_patients"], empty["total_predictions"], empty["recent_patients"]) == (0, 0, [])

    world["admin"].post("/admin/assignments", json={"doctor_id": world["doca_id"], "patient_id": world["p2"]})
    order = lambda: [p["id"] for p in world["doca"].get("/doctor/dashboard").json()["recent_patients"]]  # noqa: E731
    assert order() == [world["p2"], world["p1"]]  # newest first
    world["pat1"].patch("/patients/me", json={"phone": "9812345678"})
    assert order() == [world["p1"], world["p2"]]  # an update moves a patient up


def test_analytics_groups_by_class_and_nepal_day(world):
    a, b, c, outside = [world["doca"].upload(world["p1"]).json()["id"] for _ in range(4)]
    hidden = world["pat2"].upload().json()["id"]
    _set_prediction(a, "glioma", "2026-03-10 18:14:59+00")  # 23:59:59 on 10 March in Nepal
    _set_prediction(b, "notumor", "2026-03-10 18:15:00+00")  # 00:00 on 11 March in Nepal
    _set_prediction(c, "glioma", "2026-03-12 05:00:00+00")
    _set_prediction(outside, "pituitary", "2026-03-12 18:15:00+00")  # 13 March in Nepal
    _set_prediction(hidden, "meningioma", "2026-03-11 05:00:00+00")  # unassigned patient
    params = {"from": "2026-03-09", "to": "2026-03-12"}
    d = world["doca"].get("/doctor/analytics", params=params).json()
    assert d["total"] == 3
    assert {x["predicted_class"]: x["count"] for x in d["by_class"]} == {
        "glioma": 2, "meningioma": 0, "pituitary": 0, "notumor": 1}
    assert [(x["day"], x["count"]) for x in d["by_day"]] == [
        ("2026-03-09", 0), ("2026-03-10", 1), ("2026-03-11", 1), ("2026-03-12", 1)]
    assert world["docb"].get("/doctor/analytics", params=params).json()["total"] == 0


def test_analytics_defaults_validation_and_roles(world):
    world["doca"].upload(world["p1"])
    d = world["doca"].get("/doctor/analytics").json()
    assert len(d["by_day"]) == 30 and d["total"] == 1 and d["by_day"][-1]["count"] == 1
    for params, code in (({"from": "2026-03-02", "to": "2026-03-01"}, 400), ({"from": "2024-01-01", "to": "2026-01-01"}, 400),
                         ({"from": "bad"}, 422), ({"to": "0001-01-05"}, 200)):
        assert world["doca"].get("/doctor/analytics", params=params).status_code == code, params
    for who in ("admin", "pat1"):
        assert world[who].get("/doctor/analytics").status_code == 403
    assert Actor().get("/doctor/analytics").status_code == 401
