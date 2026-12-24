"""Live end-to-end check: real uvicorn server + real VGG16 model + brain_tumor_test_db.

Acts like the browser frontend (Origin header, cookies, CSRF token read from the cookie)
and walks through the admin -> doctor -> patient workflow. Not collected by pytest
(slow; loads TensorFlow). Run from the backend folder:

    ..\\venv\\Scripts\\python tests\\live_integration.py path\\to\\glioma.jpg

Everything it creates is removed afterwards (test database rows and uploaded files).
"""

import os
import subprocess
import sys
import time
from pathlib import Path

import httpx
from dotenv import dotenv_values
from sqlalchemy.engine import make_url

BACKEND = Path(__file__).resolve().parents[1]
TEST_URL = make_url(dotenv_values(BACKEND / ".env")["DATABASE_URL"]).set(database="brain_tumor_test_db")
os.environ["DATABASE_URL"] = TEST_URL.render_as_string(hide_password=False)
sys.path.insert(0, str(BACKEND))

from sqlalchemy import text  # noqa: E402

from create_admin import create_admin  # noqa: E402
from database import engine  # noqa: E402

assert engine.url.database == "brain_tumor_test_db"
API, ORIGIN, PASSWORD = "http://127.0.0.1:8001", "http://localhost:5173", "Str0ng-pass!"
results = []


def check(label, condition):
    results.append(condition)
    print(f"  [{'PASS' if condition else 'FAIL'}] {label}")


class Browser:
    """One user's browser: own cookie jar; CSRF header copied from the csrf_token cookie."""

    def __init__(self):
        self.http = httpx.Client(base_url=API, headers={"Origin": ORIGIN}, timeout=120)
        self.http.get("/auth/csrf")

    def _csrf(self):
        return {"X-CSRF-Token": self.http.cookies.get("csrf_token", "")}

    def get(self, url, **kw):
        return self.http.get(url, **kw)

    def post(self, url, **kw):
        return self.http.post(url, headers=self._csrf(), **kw)

    def patch(self, url, **kw):
        return self.http.patch(url, headers=self._csrf(), **kw)

    def login(self, email):
        return self.post("/auth/login", json={"email": email, "password": PASSWORD})


def main(image: Path):
    server = subprocess.Popen([sys.executable, "-m", "uvicorn", "main:app", "--port", "8001"], cwd=BACKEND,
                              env=os.environ.copy(), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(180):
            try:
                if httpx.get(API + "/health").status_code == 200:
                    break
            except httpx.HTTPError:
                time.sleep(1)
        run(image)
    finally:
        server.terminate()
        server.wait()
        cleanup()
    print(f"\n{sum(results)}/{len(results)} checks passed")
    sys.exit(0 if all(results) else 1)


def run(image: Path):
    print("1. Accounts")
    create_admin("admin", "admin@example.com", "Admin", PASSWORD)
    admin, doctor, patient, other = Browser(), Browser(), Browser(), Browser()
    r = patient.post("/auth/register/patient", json={"username": "pat1", "email": "pat1@example.com", "password": PASSWORD,
                                                     "full_name": "Pat One", "date_of_birth": "1980-01-01", "gender": "female"})
    check("patient registers", r.status_code == 201)
    check("CORS allows the frontend with credentials",
          r.headers.get("access-control-allow-origin") == ORIGIN and r.headers.get("access-control-allow-credentials") == "true")
    other.post("/auth/register/patient", json={"username": "pat2", "email": "pat2@example.com", "password": PASSWORD,
                                               "full_name": "Pat Two", "date_of_birth": "1990-01-01", "gender": "male"})
    doctor.post("/auth/register/doctor", json={"username": "doc", "email": "doc@example.com", "password": PASSWORD,
                                               "full_name": "Dr Doc", "license_number": "LIC-1"})
    check("pending doctor cannot log in", doctor.login("doc@example.com").status_code == 403)

    print("2. Admin approves and assigns")
    check("admin logs in", admin.login("admin@example.com").status_code == 200)
    doc_id = admin.get("/admin/doctors", params={"verification_status": "pending"}).json()[0]["id"]
    check("admin approves doctor", admin.post(f"/admin/doctors/{doc_id}/approve").status_code == 200)
    patients = {p["name"]: p["id"] for p in admin.get("/patients").json()}
    check("admin assigns patient", admin.post("/admin/assignments", json={"doctor_id": doc_id, "patient_id": patients["Pat One"]}).status_code == 201)
    check("doctor logs in after approval", doctor.login("doc@example.com").status_code == 200)

    print("3. Patient uploads an MRI (real model)")
    patient.login("pat1@example.com")
    other.login("pat2@example.com")
    r = patient.post("/predict", files={"file": (image.name, image.read_bytes(), "image/jpeg")})
    pred = r.json()
    check(f"real prediction: {pred.get('predicted_class')} {pred.get('confidence', 0):.4f}", r.status_code == 200 and len(pred["probabilities"]) == 4)
    check("disclaimer included", "not a confirmed medical diagnosis" in pred["disclaimer"])
    check("patient downloads own image", patient.get(f"/predictions/{pred['id']}/image").content == image.read_bytes())

    print("4. Doctor reviews and reports")
    check("doctor sees the scan on the dashboard", [p["id"] for p in doctor.get("/doctor/dashboard").json()["recent_predictions"]] == [pred["id"]])
    check("doctor views the image", doctor.get(f"/predictions/{pred['id']}/image").status_code == 200)
    report = doctor.post("/reports", json={"prediction_id": pred["id"], "observations": "Lesion noted", "status": "draft"}).json()
    check("patient cannot see the draft", patient.get(f"/reports/{report['id']}").status_code == 404)
    check("doctor finalises", doctor.patch(f"/reports/{report['id']}", json={"status": "final"}).json()["status"] == "final")
    check("patient reads the final report", patient.get(f"/reports/{report['id']}").json()["observations"] == "Lesion noted")
    check("patient cannot edit the report", patient.patch(f"/reports/{report['id']}", json={"observations": "x"}).status_code == 403)
    check("admin cannot edit the report", admin.patch(f"/reports/{report['id']}", json={"observations": "x"}).status_code == 403)

    print("5. Isolation")
    check("other patient: prediction 404", other.get(f"/predictions/{pred['id']}").status_code == 404)
    check("other patient: image 404", other.get(f"/predictions/{pred['id']}/image").status_code == 404)
    check("other patient: report 404", other.get(f"/reports/{report['id']}").status_code == 404)
    check("anonymous: image 401", httpx.get(f"{API}/predictions/{pred['id']}/image").status_code == 401)
    check("no public uploads folder", httpx.get(f"{API}/uploads/{pred['stored_filename']}").status_code == 404)

    print("6. Session")
    check("refresh rotates the session", patient.post("/auth/refresh").status_code == 200)
    check("logout", patient.post("/auth/logout").status_code == 204)
    check("after logout: no access", patient.get("/predictions").status_code == 401)


def cleanup():
    with engine.begin() as c:
        files = [r[0] for r in c.execute(text("select stored_filename from predictions"))]
        c.execute(text("TRUNCATE users, patients, doctors, doctor_patients, predictions, medical_reports, "
                       "refresh_sessions, login_attempts, audit_logs RESTART IDENTITY CASCADE"))
    for name in files:
        (BACKEND / "uploads" / name).unlink(missing_ok=True)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
