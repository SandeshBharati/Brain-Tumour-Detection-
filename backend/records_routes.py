"""Patient records, MRI predictions, images, medical reports and dashboards.

Every endpoint requires login; which records a user sees is decided in access.py.
"""

import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile, status
from fastapi.responses import FileResponse, Response
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

import predictor
from access import (
    get_patient_or_404, get_prediction_or_404, get_report_or_404, not_found, own_patient_or_404,
    reports_query, restrict_to_visible,
)
from audit import log_action
from database import get_db
from db_models import AuditLog, DoctorPatient, MedicalReport, Patient, Prediction, User
from deps import get_current_user, require_doctor, require_patient, require_roles, verify_csrf
from report_pdf import build_report_pdf
from schemas import (
    AuditLogResponse, DoctorDashboard, PatientResponse, PatientSelfUpdate, PredictionResponse,
    ReportCreate, ReportResponse, ReportUpdate,
)

router = APIRouter(tags=["records"], dependencies=[Depends(verify_csrf)])

UPLOAD_DIR = Path(__file__).resolve().parent / "uploads"
UPLOAD_DIR.mkdir(exist_ok=True)
ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png"}
MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB


def _page(limit: int, offset: int) -> tuple[int, int]:
    return min(max(limit, 1), 100), max(offset, 0)


# ---------- patients ----------
@router.get("/patients/me", response_model=PatientResponse)
def my_patient_profile(db: Session = Depends(get_db), user: User = Depends(require_patient)):
    return own_patient_or_404(db, user)


@router.patch("/patients/me", response_model=PatientResponse)
def update_my_profile(data: PatientSelfUpdate, request: Request, db: Session = Depends(get_db),
                      user: User = Depends(require_patient)):
    patient = own_patient_or_404(db, user)
    changes = data.model_dump(exclude_unset=True, exclude_none=True)
    for field, value in changes.items():
        setattr(patient, field, value)
    if "name" in changes:
        user.full_name = changes["name"]
    log_action(db, request, "update_own_profile", user.id, "patient", patient.id, {"fields": sorted(changes)})
    db.commit()
    db.refresh(patient)
    return patient


@router.get("/patients", response_model=list[PatientResponse])
def list_patients(q: str | None = None, limit: int = 50, offset: int = 0, db: Session = Depends(get_db),
                  user: User = Depends(get_current_user)):
    """Admin: all patients. Doctor: assigned patients. Patient: only themselves."""
    query = restrict_to_visible(select(Patient), Patient.id, user).order_by(Patient.name)
    if q:
        like = f"%{q.strip()}%"
        query = query.where(or_(Patient.name.ilike(like), Patient.patient_code.ilike(like),
                                Patient.email.ilike(like)))
    limit, offset = _page(limit, offset)
    return db.scalars(query.limit(limit).offset(offset)).all()


@router.get("/patients/{patient_id}", response_model=PatientResponse)
def get_patient(patient_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return get_patient_or_404(db, user, patient_id)


@router.get("/patients/{patient_id}/predictions", response_model=list[PredictionResponse])
def patient_predictions(patient_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    get_patient_or_404(db, user, patient_id)
    return db.scalars(select(Prediction).where(Prediction.patient_id == patient_id)
                      .order_by(Prediction.created_at.desc())).all()


# ---------- predictions ----------
@router.post("/predict", response_model=PredictionResponse)
async def predict(request: Request, file: UploadFile = File(...), patient_id: int | None = Form(None),
                  db: Session = Depends(get_db), user: User = Depends(require_roles("doctor", "patient"))):
    """Upload an MRI image. Patients upload for themselves; doctors for an assigned patient."""
    if user.role == "patient":
        patient = own_patient_or_404(db, user)
        if patient_id is not None and patient_id != patient.id:
            raise not_found("Patient")
    else:
        if patient_id is None:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "patient_id is required.")
        patient = get_patient_or_404(db, user, patient_id)

    extension = Path(file.filename or "").suffix.lower()
    if extension not in ALLOWED_EXTENSIONS:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Only JPG and PNG images are allowed.")
    content = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "Image must be 10 MB or smaller.")

    stored_filename = f"{uuid.uuid4().hex}{extension}"
    saved_path = UPLOAD_DIR / stored_filename
    saved_path.write_bytes(content)
    try:
        result = predictor.predict(saved_path)
    except Exception as exc:
        saved_path.unlink(missing_ok=True)
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Could not process image: {exc}") from exc

    record = Prediction(patient_id=patient.id, user_id=user.id, original_filename=file.filename,
                        stored_filename=stored_filename, **result)
    db.add(record)
    db.flush()
    log_action(db, request, "create_prediction", user.id, "prediction", record.id, {"patient_id": patient.id})
    db.commit()
    db.refresh(record)
    return record


@router.get("/predictions", response_model=list[PredictionResponse])
def list_predictions(limit: int = 50, offset: int = 0, db: Session = Depends(get_db),
                     user: User = Depends(get_current_user)):
    limit, offset = _page(limit, offset)
    query = restrict_to_visible(select(Prediction), Prediction.patient_id, user)
    return db.scalars(query.order_by(Prediction.created_at.desc()).limit(limit).offset(offset)).all()


@router.get("/predictions/{prediction_id}", response_model=PredictionResponse)
def get_prediction(prediction_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return get_prediction_or_404(db, user, prediction_id)


@router.get("/predictions/{prediction_id}/image")
def prediction_image(prediction_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """The MRI image, served only to users allowed to see the prediction."""
    prediction = get_prediction_or_404(db, user, prediction_id)
    path = UPLOAD_DIR / prediction.stored_filename
    if not path.is_file():
        raise not_found("Image")
    return FileResponse(path, headers={"Cache-Control": "private, no-store"})


# ---------- medical reports ----------
def _set_status(report: MedicalReport, new_status: str) -> None:
    """Change the status and keep finalized_at in step. Editing a final report keeps its date."""
    if new_status == "final" and report.status != "final":
        report.finalized_at = func.now()
    elif new_status == "draft":
        report.finalized_at = None
    report.status = new_status


def _report_response(report: MedicalReport) -> ReportResponse:
    return ReportResponse.model_validate({**{c: getattr(report, c) for c in ReportResponse.model_fields
                                             if c not in ("doctor_name", "doctor_user_id")},
                                          "doctor_name": report.doctor.user.full_name,
                                          "doctor_user_id": report.doctor.user_id})


@router.get("/reports", response_model=list[ReportResponse])
def list_reports(patient_id: int | None = None, report_status: str | None = None, limit: int = 50,
                 offset: int = 0, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    query = reports_query(user)
    if patient_id:
        query = query.where(MedicalReport.patient_id == patient_id)
    if report_status:
        query = query.where(MedicalReport.status == report_status)
    limit, offset = _page(limit, offset)
    return [_report_response(r) for r in
            db.scalars(query.order_by(MedicalReport.updated_at.desc()).limit(limit).offset(offset))]


@router.get("/reports/{report_id}", response_model=ReportResponse)
def get_report(report_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return _report_response(get_report_or_404(db, user, report_id))


@router.get("/reports/{report_id}/pdf")
def download_report(report_id: int, request: Request, db: Session = Depends(get_db),
                    user: User = Depends(get_current_user)):
    """A final report as PDF. Same access rules as reading it; drafts have no PDF for anyone."""
    report = get_report_or_404(db, user, report_id)
    if report.status != "final":
        raise HTTPException(status.HTTP_409_CONFLICT, "Only finalized reports can be downloaded.")
    pdf = build_report_pdf(report)
    log_action(db, request, "download_report", user.id, "report", report.id)
    db.commit()
    return Response(pdf, media_type="application/pdf", headers={
        "Content-Disposition": f'attachment; filename="medical-report-{report_id}.pdf"',
        "Cache-Control": "private, no-store"})


@router.post("/reports", response_model=ReportResponse, status_code=201)
def create_report(data: ReportCreate, request: Request, db: Session = Depends(get_db),
                  user: User = Depends(require_doctor)):
    prediction = get_prediction_or_404(db, user, data.prediction_id)  # assigned patients only
    if prediction.report is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "A report already exists for this prediction; update it instead.")
    report = MedicalReport(prediction_id=prediction.id, patient_id=prediction.patient_id,
                           doctor_id=user.doctor_profile.id,
                           **data.model_dump(exclude={"prediction_id", "status"}))
    _set_status(report, data.status)
    db.add(report)
    db.flush()
    log_action(db, request, "create_report", user.id, "report", report.id, {"status": report.status})
    db.commit()
    db.refresh(report)
    return _report_response(report)


@router.patch("/reports/{report_id}", response_model=ReportResponse)
def update_report(report_id: int, data: ReportUpdate, request: Request, db: Session = Depends(get_db),
                  user: User = Depends(require_doctor)):
    """Only the doctor who wrote the report can change it (admins and patients cannot)."""
    report = get_report_or_404(db, user, report_id)
    if report.doctor_id != user.doctor_profile.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only the report's author can edit it.")
    changes = data.model_dump(exclude_unset=True)
    for field, value in changes.items():
        if field != "status":
            setattr(report, field, value)
        elif value is not None:
            _set_status(report, value)
    log_action(db, request, "update_report", user.id, "report", report.id, {"fields": sorted(changes)})
    db.commit()
    db.refresh(report)
    return _report_response(report)


# ---------- doctor dashboard and own activity ----------
@router.get("/doctor/dashboard", response_model=DoctorDashboard)
def doctor_dashboard(db: Session = Depends(get_db), user: User = Depends(require_doctor)):
    assigned = select(DoctorPatient.patient_id).where(DoctorPatient.doctor_id == user.doctor_profile.id)
    predictions = select(Prediction).where(Prediction.patient_id.in_(assigned))
    pending = predictions.outerjoin(MedicalReport).where(
        or_(MedicalReport.id.is_(None), MedicalReport.status == "draft"))
    completed = select(MedicalReport).where(MedicalReport.patient_id.in_(assigned), MedicalReport.status == "final")

    def count(query):
        return db.scalar(select(func.count()).select_from(query.subquery()))

    return DoctorDashboard(
        assigned_patients=count(assigned),
        pending_reports=count(pending),
        completed_reports=count(completed),
        recent_predictions=db.scalars(predictions.order_by(Prediction.created_at.desc()).limit(10)).all(),
    )


@router.get("/audit-logs/me", response_model=list[AuditLogResponse])
def my_activity(limit: int = 50, offset: int = 0, db: Session = Depends(get_db),
                user: User = Depends(get_current_user)):
    limit, offset = _page(limit, offset)
    return db.scalars(select(AuditLog).where(AuditLog.user_id == user.id)
                      .order_by(AuditLog.id.desc()).limit(limit).offset(offset)).all()
