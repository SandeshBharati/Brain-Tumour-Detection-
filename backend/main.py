"""FastAPI application: middleware and routers.

  auth_routes     /auth/...      registration, login, refresh, logout
  admin_routes    /admin/...     doctors, patients, assignments, statistics, audit logs
  records_routes  /patients, /predict, /predictions, /reports, /doctor/dashboard

Uploaded MRI images are NOT served as public static files; they are returned only
by GET /predictions/{id}/image after a permission check.
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

import config
from admin_routes import router as admin_router
from auth_routes import router as auth_router
from records_routes import router as records_router

# Tables are created and changed by Alembic migrations, not here:
#   cd backend && ..\venv\Scripts\alembic upgrade head
app = FastAPI(title="Brain Tumor Detection API")

# Explicit origins only: browsers refuse credentialed requests with a "*" origin.
app.add_middleware(
    CORSMiddleware,
    allow_origins=config.CORS_ORIGINS,
    allow_credentials=True,  # needed for the HttpOnly auth cookies
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Content-Type", "X-CSRF-Token"],
)

app.include_router(auth_router)
app.include_router(admin_router)
app.include_router(records_router)


@app.get("/health")
def health():
    return {"status": "ok"}
