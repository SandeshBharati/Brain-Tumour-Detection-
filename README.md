# Brain Tumor Detection System

An academic web application that classifies brain MRI images into **Glioma**, **Meningioma**, **Pituitary Tumor** or **No Tumor** with a VGG16 transfer-learning model. It has role-based access for administrators, doctors and patients.

> **Not a medical device.** AI predictions support clinical decisions only. They are not confirmed diagnoses, and a qualified doctor must review every result.

| Part | Technology |
|---|---|
| Model | TensorFlow / Keras, VGG16 (pre-trained, not retrained here) |
| Backend | FastAPI, SQLAlchemy 2.1, Alembic, PostgreSQL 18 |
| Authentication | JWT (PyJWT) in HttpOnly cookies, Argon2id (argon2-cffi), CSRF double-submit |
| Frontend | React 18 + Vite, React Router, Axios, Inter (bundled locally) |
| Tests | Pytest on a separate PostgreSQL test database |

---

## 1. Roles

| | Admin | Doctor | Patient |
|---|---|---|---|
| Sign-up | Command-line script only | Self-registers; **pending** until an admin approves | Self-registers |
| Manage doctors (approve, reject, activate, deactivate) | Yes | No | No |
| Manage patient records and doctor-patient assignments | Yes | No | No |
| See patients | All | Assigned only | Own profile |
| Upload MRI | No | For assigned patients | For themselves |
| See predictions and images | All | Assigned patients | Own |
| Write medical reports | No | Yes (only the author can edit) | No |
| Read medical reports | All (read-only) | Assigned patients | Own, **final reports only** |
| Audit log | Everyone's | Own | Own |

All permissions are enforced on the backend. The frontend only hides navigation. A record the user may not see returns **404**, so its existence is not revealed.

---

## 2. Project structure

```
BrainTumourProject/
├── backend/
│   ├── ml_models/            final_model.keras (not in Git, ~290 MB), meta.json
│   ├── uploads/              uploaded MRI images (not in Git; never served publicly)
│   ├── alembic/              database migrations 0001-0004
│   ├── tests/                pytest suite + live_integration.py
│   ├── main.py               app setup, CORS, routers
│   ├── auth_routes.py        /auth: register, login, refresh, logout, me, csrf
│   ├── admin_routes.py       /admin: stats, doctors, patients, assignments, audit logs
│   ├── records_routes.py     /patients, /predict, /predictions, /reports (+ PDF), /doctor/dashboard, /doctor/analytics
│   ├── report_pdf.py         layout of the downloadable medical report PDF
│   ├── access.py             record-level access rules (one place)
│   ├── deps.py               current user, role checks, CSRF check
│   ├── security.py           Argon2id, JWT, token hashing
│   ├── predictor.py          loads the model, preprocesses, predicts (with flip TTA)
│   ├── db_models.py          SQLAlchemy models (9 tables)
│   ├── schemas.py            Pydantic request/response models
│   ├── config.py             settings from .env
│   ├── audit.py              audit log helper
│   ├── create_admin.py       creates an admin account
│   ├── database.py           engine and session
│   ├── requirements.txt
│   └── .env.example
└── frontend/
    └── src/
        ├── api/client.js     Axios: cookies, CSRF header, automatic refresh
        ├── auth/             AuthContext, ProtectedRoute
        ├── components/       Layout (per-role navigation), UI, medical components
        ├── pages/            auth, admin, doctor, patient and shared pages
        └── styles.css        Medical Professional theme
```

---

## 3. Installation

**Requirements:** Windows/macOS/Linux, Python 3.12, Node.js 20+, PostgreSQL 16+ (developed on 18).

### 3.1 Database

Create two empty databases, one for the app and one for tests (for example in pgAdmin):

```sql
CREATE DATABASE brain_tumor_db;
CREATE DATABASE brain_tumor_test_db;
```

### 3.2 Backend

```bash
# from the project root
python -m venv venv
venv\Scripts\activate                  # macOS/Linux: source venv/bin/activate
pip install -r backend/requirements.txt

cd backend
copy .env.example .env                 # macOS/Linux: cp .env.example .env
```

Edit `backend/.env`. See §4 for every setting. At minimum, set `DATABASE_URL` and a random `JWT_SECRET_KEY`:

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Copy the model files `final_model.keras` and `meta.json` into `backend/ml_models/`, then create the tables and the first admin:

```bash
alembic upgrade head                   # creates all tables (migrations 0001-0004)
python create_admin.py                 # prompts for username, email, name, password
uvicorn main:app --reload              # API on http://localhost:8000 (docs: /docs)
```

### 3.3 Frontend

```bash
cd frontend
npm install
npm run dev                            # http://localhost:5173
```

Open **`http://localhost:5173`**, not `127.0.0.1`. The frontend and the API must both use `localhost`, so that the browser treats them as the same site and sends the login cookies.

The API address defaults to `http://localhost:8000`. To change it, copy `frontend/.env.example` to `frontend/.env` and set `VITE_API_URL`.

### 3.4 First run

1. Sign in as the admin you created.
2. In another browser (or a private window), register a patient and request a doctor account.
3. As admin: **Doctors**, then approve the doctor. **Assignments**, then assign the patient to the doctor.
4. As the patient: upload an MRI image from the dashboard.
5. As the doctor: open the scan, write the report and **Finalise** it. The patient can now read it.

---

## 4. Environment variables (`backend/.env`)

| Variable | Default | Purpose |
|---|---|---|
| `DATABASE_URL` | — | `postgresql://user:password@localhost:5432/brain_tumor_db` |
| `JWT_SECRET_KEY` | — (required, ≥ 32 chars) | Signs the JWTs. Keep it secret; changing it logs everyone out. |
| `ACCESS_TOKEN_MINUTES` | `15` | Access token lifetime |
| `REFRESH_TOKEN_DAYS` | `7` | Refresh token lifetime |
| `COOKIE_SECURE` | `false` | Set `true` in production (cookies only over HTTPS) |
| `COOKIE_SAMESITE` | `lax` | `lax`, `strict` or `none` (`none` requires `COOKIE_SECURE=true`) |
| `COOKIE_DOMAIN` | empty | Cookie domain, if the frontend and API share a parent domain |
| `CORS_ORIGINS` | `http://localhost:5173` | Comma-separated frontend origins allowed to call the API with cookies |

The tests do not use a separate variable. They derive the test database from `DATABASE_URL`, replacing the database name with `brain_tumor_test_db`.

`.env` is excluded from Git. Never commit it.

---

## 5. How authentication and authorization work

**Passwords** are hashed with **Argon2id**. When an email is unknown, a dummy hash is still checked, so a login takes the same time either way, and a wrong password and an unknown email return the same message.

**Tokens** are JWTs (HS256), stored only in **HttpOnly cookies**. JavaScript cannot read them, and they are never put in `localStorage` or `sessionStorage`.

| Cookie | Lifetime | Sent to | Readable by the page |
|---|---|---|---|
| `access_token` | 15 min | every path | No |
| `refresh_token` | 7 days | `/auth` only | No |
| `csrf_token` | 7 days | every path | Yes (by design) |

**Refresh rotation and reuse detection.** Each login creates a *session family* in `refresh_sessions`. Each refresh token is stored only as a **SHA-256 hash** and can be used once: refreshing marks it as replaced and issues a new one. If a replaced token is presented again, it may have been stolen, so **every session in that family is revoked** and a `refresh_token_reuse` audit entry is written. Concurrent refreshes with the same token are handled one at a time (`SELECT … FOR UPDATE`). The frontend sends only one refresh request at a time, shared by all waiting requests, so normal use never trips this check.

**Logout** revokes the session family and clears the cookies.

**CSRF.** Every POST, PUT, PATCH and DELETE must send an `X-CSRF-Token` header equal to the `csrf_token` cookie (double-submit). Another website can make the browser send cookies, but it cannot read the cookie to copy it into the header. Login issues a fresh CSRF token.

**Rate limiting.** 5 failed logins for the same email and IP within 15 minutes block further attempts with HTTP 429, even with the correct password. A successful login resets the count. Attempts are stored in `login_attempts`, so no Redis is needed.

**Authorization.** `deps.py` reads the user from the access token and **re-reads their role and status from the database on every request**, so deactivating an account or withdrawing a doctor's approval takes effect immediately. Role checks (`require_admin`, `require_doctor`, `require_patient`) guard each endpoint, and `access.py` restricts every query to the records the user may see.

**CORS** allows only the origins in `CORS_ORIGINS`, with credentials, and only the methods and headers the app uses.

---

## 6. Database

Nine tables, managed by **Alembic** (`backend/alembic/versions`):

| Table | Purpose |
|---|---|
| `users` | Accounts: username, email, Argon2id hash, role (`admin`/`doctor`/`patient`), active flag |
| `doctors` | Doctor profile, license number (unique), verification status (`pending`/`approved`/`rejected`) |
| `patients` | Patient details, optional link to the patient's own account |
| `doctor_patients` | Assignments (each doctor-patient pair unique) |
| `predictions` | Model results: class, confidence, probabilities, stored image name, patient, uploader |
| `medical_reports` | One report per prediction: observations, diagnosis notes, recommendations, draft/final |
| `refresh_sessions` | Hashed refresh tokens, session families, revocation |
| `login_attempts` | Login history for rate limiting |
| `audit_logs` | Important actions (logins, approvals, assignments, uploads, report changes, …) |

| Migration | Change |
|---|---|
| `0001` | Baseline: the original `users`, `patients`, `predictions` tables. The existing database was *stamped* at this revision, not recreated. |
| `0002` | Roles, doctor profiles, assignments, reports, sessions, login attempts, audit logs. Refuses to run if users already exist. |
| `0003` | `predictions.patient_id` and `user_id` become required. Refuses to run if any row lacks them. |
| `0004` | Adds `medical_reports.finalized_at` (nullable). Existing rows are unchanged. |

No foreign key cascades deletes. Accounts are deactivated rather than deleted, so history is kept.

**Backups:** take one before running any migration on real data:

```bash
"C:\Program Files\PostgreSQL\18\bin\pg_dump" -U postgres -F c -f brain_tumor_db.dump brain_tumor_db
```

---

## 7. The model

- `predictor.py` reproduces the training notebook's inference pipeline exactly:
  - decode with `tf.io.decode_image`;
  - resize to 224 × 224 with bilinear resizing;
  - keep raw pixels 0-255.
- **No** division by 255 and **no** extra VGG preprocessing are applied, because the model contains its own `VGGPreprocess` layer (RGB to BGR, ImageNet mean subtraction).
- `meta.json` has `use_tta: true`, so each prediction averages the original image with its horizontal flip.
- **Measured on the 1,600-image test set:** 93.31% accuracy, macro F1 0.931. Glioma is the weakest class (recall 0.79).
- To test the model alone: `python backend/predictor.py path/to/image.jpg`.

---

## 8. Testing

Tests never touch `brain_tumor_db`. `tests/conftest.py` switches to `brain_tumor_test_db`, refuses to run otherwise, migrates it to the latest version, empties it between tests, and replaces the model with a stub (no TensorFlow load).

```bash
cd backend
pytest tests -q                                            # 66 tests, about 1.5 minutes
python tests/live_integration.py path/to/glioma.jpg        # real server + real model, about 1 minute
```

**Last results:** 66 of 66 automated tests passed, and 25 of 25 live end-to-end checks passed (real model: `Te-gl_10.jpg` classified as glioma at 95.38%).

The tests cover:
- registration and login, password hashing, JWT expiry and tampering;
- refresh rotation and reuse detection, CSRF, logout, rate limiting;
- role checks, doctor verification, deactivated accounts;
- assignments, patient data isolation, prediction ownership and upload permissions;
- medical report access, cross-user 404s, and CORS.

---

## 9. Known limitations

- **Academic prototype.** The model is not clinically validated. About 1 in 5 glioma test images is misclassified, some as "No Tumor".
- **Browser check.** The React pages were built and their API flow tested end to end, but clicking through every page in a real browser is left to the user.
- **CPU only.** TensorFlow has no GPU support on native Windows, so a prediction takes a few seconds, and the first one after startup about 10 s while the model loads.
- **No email.** There is no email verification and no password reset. Admins create accounts with temporary passwords.
- **Registration reveals existing accounts.** It answers "already registered" (HTTP 409) for an existing email or username.
- **Report history.** Final reports remain editable by their author, and only the latest version is kept (`updated_at` records the change).
- **Lists show at most 100 rows.** There are no pagination controls.
- **Deployment.** The frontend and API must be on the same site for cookies, or `COOKIE_*` and `CORS_ORIGINS` must be configured. Use HTTPS with `COOKIE_SECURE=true` in production.
- **Data protection.** Use made-up patient data for demos. Real patient data would need proper data-protection measures that are out of scope here.
