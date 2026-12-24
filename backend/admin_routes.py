"""Admin endpoints: statistics, doctor management, patient management,
assignments and audit logs. Admins manage access; they cannot edit clinical reports."""

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

import security
from access import not_found
from audit import log_action
from database import get_db
from db_models import AuditLog, Doctor, DoctorPatient, MedicalReport, Patient, Prediction, RefreshSession, User
from deps import require_admin, verify_csrf
from schemas import (
    AdminStats, AssignmentCreate, AssignmentResponse, AuditLogResponse, DoctorRegister,
    DoctorResponse, PatientCreate, PatientResponse, PatientUpdate,
)

router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(verify_csrf)])


def doctor_response(doctor: Doctor) -> DoctorResponse:
    u = doctor.user
    return DoctorResponse(
        id=doctor.id, user_id=u.id, username=u.username, email=u.email, full_name=u.full_name,
        is_active=u.is_active, specialization=doctor.specialization, license_number=doctor.license_number,
        phone=doctor.phone, verification_status=doctor.verification_status,
        verified_at=doctor.verified_at, created_at=doctor.created_at,
    )


def _commit_or_conflict(db: Session, message: str) -> None:
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, message) from None


# ---------- statistics ----------
@router.get("/stats", response_model=AdminStats)
def stats(db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    def count(query):
        return db.scalar(select(func.count()).select_from(query.subquery()))

    doctors = select(Doctor).join(User, Doctor.user_id == User.id)
    return AdminStats(
        doctors_total=count(doctors),
        doctors_active=count(doctors.where(Doctor.verification_status == "approved", User.is_active.is_(True))),
        doctors_inactive=count(doctors.where(User.is_active.is_(False))),
        doctors_pending=count(doctors.where(Doctor.verification_status == "pending")),
        doctors_rejected=count(doctors.where(Doctor.verification_status == "rejected")),
        patients_total=count(select(Patient)),
        predictions_total=count(select(Prediction)),
        reports_total=count(select(MedicalReport)),
        recent_activity=db.scalars(select(AuditLog).order_by(AuditLog.id.desc()).limit(10)).all(),
    )


# ---------- doctors ----------
@router.get("/doctors", response_model=list[DoctorResponse])
def list_doctors(verification_status: str | None = None, db: Session = Depends(get_db),
                 admin: User = Depends(require_admin)):
    query = select(Doctor).order_by(Doctor.id)
    if verification_status:
        query = query.where(Doctor.verification_status == verification_status)
    return [doctor_response(d) for d in db.scalars(query)]


@router.post("/doctors", response_model=DoctorResponse, status_code=201)
def create_doctor(data: DoctorRegister, request: Request, db: Session = Depends(get_db),
                  admin: User = Depends(require_admin)):
    """Admin-created doctor accounts are approved immediately."""
    user = User(username=data.username, email=data.email, full_name=data.full_name, role="doctor",
                hashed_password=security.hash_password(data.password))
    doctor = Doctor(user=user, license_number=data.license_number, specialization=data.specialization,
                    phone=data.phone, verification_status="approved", verified_by=admin.id,
                    verified_at=security.now_utc())
    db.add(doctor)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Username, email or license number is already registered.") from None
    log_action(db, request, "create_doctor", admin.id, "doctor", doctor.id)
    _commit_or_conflict(db, "Username, email or license number is already registered.")
    return doctor_response(doctor)


def _get_doctor(db: Session, doctor_id: int) -> Doctor:
    doctor = db.get(Doctor, doctor_id)
    if doctor is None:
        raise not_found("Doctor")
    return doctor


def _set_verification(doctor_id: int, new_status: str, request: Request, db: Session, admin: User):
    doctor = _get_doctor(db, doctor_id)
    doctor.verification_status = new_status
    doctor.verified_by = admin.id
    doctor.verified_at = security.now_utc()
    if new_status != "approved":
        _revoke_sessions(db, doctor.user_id)
    log_action(db, request, f"doctor_{new_status}", admin.id, "doctor", doctor.id)
    db.commit()
    return doctor_response(doctor)


@router.post("/doctors/{doctor_id}/approve", response_model=DoctorResponse)
def approve_doctor(doctor_id: int, request: Request, db: Session = Depends(get_db),
                   admin: User = Depends(require_admin)):
    return _set_verification(doctor_id, "approved", request, db, admin)


@router.post("/doctors/{doctor_id}/reject", response_model=DoctorResponse)
def reject_doctor(doctor_id: int, request: Request, db: Session = Depends(get_db),
                  admin: User = Depends(require_admin)):
    return _set_verification(doctor_id, "rejected", request, db, admin)


# ---------- account activation (doctors and patients; not admins) ----------
def _revoke_sessions(db: Session, user_id: int) -> None:
    db.execute(update(RefreshSession)
               .where(RefreshSession.user_id == user_id, RefreshSession.revoked_at.is_(None))
               .values(revoked_at=security.now_utc()))


def _set_active(user_id: int, active: bool, request: Request, db: Session, admin: User) -> dict:
    user = db.get(User, user_id)
    if user is None or user.role == "admin":
        raise not_found("User")
    user.is_active = active
    if not active:
        _revoke_sessions(db, user.id)  # signs the user out everywhere
    log_action(db, request, "activate_user" if active else "deactivate_user", admin.id, "user", user.id)
    db.commit()
    return {"id": user.id, "role": user.role, "is_active": user.is_active}


@router.post("/users/{user_id}/activate")
def activate_user(user_id: int, request: Request, db: Session = Depends(get_db),
                  admin: User = Depends(require_admin)):
    return _set_active(user_id, True, request, db, admin)


@router.post("/users/{user_id}/deactivate")
def deactivate_user(user_id: int, request: Request, db: Session = Depends(get_db),
                    admin: User = Depends(require_admin)):
    return _set_active(user_id, False, request, db, admin)


# ---------- patients ----------
@router.post("/patients", response_model=PatientResponse, status_code=201)
def create_patient(data: PatientCreate, request: Request, db: Session = Depends(get_db),
                   admin: User = Depends(require_admin)):
    patient = Patient(**data.model_dump(), created_by=admin.id)
    db.add(patient)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Patient code is already in use.") from None
    log_action(db, request, "create_patient", admin.id, "patient", patient.id)
    db.commit()
    return patient


@router.patch("/patients/{patient_id}", response_model=PatientResponse)
def update_patient(patient_id: int, data: PatientUpdate, request: Request, db: Session = Depends(get_db),
                   admin: User = Depends(require_admin)):
    patient = db.get(Patient, patient_id)
    if patient is None:
        raise not_found("Patient")
    changes = data.model_dump(exclude_unset=True)
    for field, value in changes.items():
        setattr(patient, field, value)
    log_action(db, request, "update_patient", admin.id, "patient", patient.id, {"fields": sorted(changes)})
    _commit_or_conflict(db, "Patient code is already in use.")
    db.refresh(patient)
    return patient


# ---------- assignments ----------
@router.get("/assignments", response_model=list[AssignmentResponse])
def list_assignments(doctor_id: int | None = None, patient_id: int | None = None,
                     db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    query = select(DoctorPatient).order_by(DoctorPatient.id)
    if doctor_id:
        query = query.where(DoctorPatient.doctor_id == doctor_id)
    if patient_id:
        query = query.where(DoctorPatient.patient_id == patient_id)
    return db.scalars(query).all()


@router.post("/assignments", response_model=AssignmentResponse, status_code=201)
def create_assignment(data: AssignmentCreate, request: Request, db: Session = Depends(get_db),
                      admin: User = Depends(require_admin)):
    doctor = _get_doctor(db, data.doctor_id)
    if doctor.verification_status != "approved" or not doctor.user.is_active:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Only approved, active doctors can be assigned patients.")
    if db.get(Patient, data.patient_id) is None:
        raise not_found("Patient")
    assignment = DoctorPatient(doctor_id=doctor.id, patient_id=data.patient_id, assigned_by=admin.id)
    db.add(assignment)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "This patient is already assigned to this doctor.") from None
    log_action(db, request, "assign_patient", admin.id, "assignment", assignment.id,
               {"doctor_id": doctor.id, "patient_id": data.patient_id})
    db.commit()
    return assignment


@router.delete("/assignments/{assignment_id}", status_code=204)
def delete_assignment(assignment_id: int, request: Request, db: Session = Depends(get_db),
                      admin: User = Depends(require_admin)):
    """Removing an assignment only ends the doctor's access; reports stay."""
    assignment = db.get(DoctorPatient, assignment_id)
    if assignment is None:
        raise not_found("Assignment")
    log_action(db, request, "unassign_patient", admin.id, "assignment", assignment.id,
               {"doctor_id": assignment.doctor_id, "patient_id": assignment.patient_id})
    db.delete(assignment)
    db.commit()


# ---------- audit logs ----------
@router.get("/audit-logs", response_model=list[AuditLogResponse])
def audit_logs(user_id: int | None = None, action: str | None = None, limit: int = 50, offset: int = 0,
               db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    query = select(AuditLog).order_by(AuditLog.id.desc())
    if user_id:
        query = query.where(AuditLog.user_id == user_id)
    if action:
        query = query.where(AuditLog.action == action)
    return db.scalars(query.limit(min(limit, 200)).offset(max(offset, 0))).all()

