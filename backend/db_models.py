"""Database tables (SQLAlchemy).

The schema is managed by Alembic (backend/alembic/versions). After changing a
model here, write a matching migration; the app no longer creates tables itself.

    users ─┬─ doctors ──< doctor_patients >── patients ─< predictions ─ medical_reports
           └─ (one account per doctor or patient)

  * users            login accounts with a role: admin, doctor or patient
  * doctors          doctor profile and admin verification status
  * patients         patient details, optionally linked to the patient's own account
  * doctor_patients  which doctors are assigned to which patients (admin-managed)
  * predictions      model results for uploaded MRI images
  * medical_reports  one doctor-written report per prediction
  * refresh_sessions hashed refresh tokens, for login sessions and logout
  * login_attempts   recent logins, for rate limiting
  * audit_logs       important actions, for the admin's activity view

Rows that other rows point to cannot be deleted (no ON DELETE CASCADE):
accounts are deactivated instead, so history is never lost.
"""

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Column,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import relationship

from database import Base

ROLES = ("admin", "doctor", "patient")
GENDERS = ("male", "female", "other")
VERIFICATION_STATUSES = ("pending", "approved", "rejected")
REPORT_STATUSES = ("draft", "final")


def created_at_column():
    return Column(DateTime(timezone=True), server_default=func.now(), nullable=False)


def updated_at_column():
    return Column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class User(Base):
    """A login account. Passwords are stored only as hashes."""

    __tablename__ = "users"
    __table_args__ = (CheckConstraint(f"role IN {ROLES}", name="ck_users_role"),)

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(50), unique=True, nullable=False, index=True)
    email = Column(String(255), unique=True, nullable=False, index=True)
    hashed_password = Column(String(255), nullable=False)
    full_name = Column(String(100), nullable=False)
    role = Column(String(10), nullable=False)  # one of ROLES
    is_active = Column(Boolean, nullable=False, server_default="true")  # deactivate instead of delete
    last_login_at = Column(DateTime(timezone=True), nullable=True)
    created_at = created_at_column()
    updated_at = updated_at_column()

    doctor_profile = relationship(
        "Doctor", back_populates="user", uselist=False, foreign_keys="Doctor.user_id"
    )
    patient_profile = relationship(
        "Patient", back_populates="user", uselist=False, foreign_keys="Patient.user_id"
    )


class Doctor(Base):
    """Doctor profile. A doctor can use doctor features only when approved and active."""

    __tablename__ = "doctors"
    __table_args__ = (
        CheckConstraint(
            f"verification_status IN {VERIFICATION_STATUSES}", name="ck_doctors_verification_status"
        ),
    )

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), unique=True, nullable=False)
    specialization = Column(String(100), nullable=True)
    license_number = Column(String(50), unique=True, nullable=False)
    phone = Column(String(20), nullable=True)
    verification_status = Column(String(10), nullable=False, server_default="pending")
    verified_by = Column(Integer, ForeignKey("users.id"), nullable=True)  # the admin who decided
    verified_at = Column(DateTime(timezone=True), nullable=True)
    created_at = created_at_column()
    updated_at = updated_at_column()

    user = relationship("User", back_populates="doctor_profile", foreign_keys=[user_id])
    assignments = relationship("DoctorPatient", back_populates="doctor")
    reports = relationship("MedicalReport", back_populates="doctor")


class Patient(Base):
    """Patient details. Use made-up data for testing and demos."""

    __tablename__ = "patients"
    __table_args__ = (CheckConstraint(f"gender IN {GENDERS}", name="ck_patients_gender"),)

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), unique=True, nullable=True)  # own account, if any
    patient_code = Column(String(20), unique=True, nullable=True)  # optional short ID, e.g. P-0001
    name = Column(String(100), nullable=False)
    date_of_birth = Column(Date, nullable=False)  # age is calculated from this
    gender = Column(String(10), nullable=False)  # one of GENDERS
    phone = Column(String(20), nullable=True)
    email = Column(String(255), nullable=True)
    notes = Column(Text, nullable=True)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)  # NULL if self-registered
    created_at = created_at_column()
    updated_at = updated_at_column()

    user = relationship("User", back_populates="patient_profile", foreign_keys=[user_id])
    assignments = relationship("DoctorPatient", back_populates="patient")
    predictions = relationship("Prediction", back_populates="patient")
    reports = relationship("MedicalReport", back_populates="patient")


class DoctorPatient(Base):
    """Assignment of a patient to a doctor. A patient may have several doctors."""

    __tablename__ = "doctor_patients"
    __table_args__ = (
        UniqueConstraint("doctor_id", "patient_id", name="uq_doctor_patients_doctor_patient"),
    )

    id = Column(Integer, primary_key=True)
    doctor_id = Column(Integer, ForeignKey("doctors.id"), nullable=False)
    patient_id = Column(Integer, ForeignKey("patients.id"), nullable=False, index=True)
    assigned_by = Column(Integer, ForeignKey("users.id"), nullable=False)  # the admin
    assigned_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    doctor = relationship("Doctor", back_populates="assignments")
    patient = relationship("Patient", back_populates="assignments")


class Prediction(Base):
    """One model result for one uploaded MRI image."""

    __tablename__ = "predictions"

    id = Column(Integer, primary_key=True, index=True)
    # Still optional so the current /predict endpoint keeps working. A later
    # migration makes them required, together with the authenticated /predict.
    patient_id = Column(Integer, ForeignKey("patients.id"), nullable=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)  # who uploaded it
    original_filename = Column(String(255), nullable=False)
    stored_filename = Column(String(255), nullable=False, unique=True)
    predicted_class = Column(String(50), nullable=False)
    confidence = Column(Float, nullable=False)
    probabilities = Column(JSON, nullable=False)
    created_at = created_at_column()

    patient = relationship("Patient", back_populates="predictions")
    uploaded_by = relationship("User")
    report = relationship("MedicalReport", back_populates="prediction", uselist=False)


class MedicalReport(Base):
    """A doctor's report on one prediction. Only its doctor may edit it."""

    __tablename__ = "medical_reports"
    __table_args__ = (
        CheckConstraint(f"status IN {REPORT_STATUSES}", name="ck_medical_reports_status"),
    )

    id = Column(Integer, primary_key=True)
    prediction_id = Column(Integer, ForeignKey("predictions.id"), unique=True, nullable=False)
    patient_id = Column(Integer, ForeignKey("patients.id"), nullable=False, index=True)
    doctor_id = Column(Integer, ForeignKey("doctors.id"), nullable=False, index=True)
    observations = Column(Text, nullable=True)
    diagnosis_notes = Column(Text, nullable=True)
    recommendations = Column(Text, nullable=True)
    status = Column(String(10), nullable=False, server_default="draft")  # draft = pending
    created_at = created_at_column()
    updated_at = updated_at_column()

    prediction = relationship("Prediction", back_populates="report")
    patient = relationship("Patient", back_populates="reports")
    doctor = relationship("Doctor", back_populates="reports")


class RefreshSession(Base):
    """One refresh token. Only its SHA-256 hash is stored.

    Each login starts a family; every refresh replaces the token with a new one in
    the same family. Reusing a replaced token revokes the whole family.
    """

    __tablename__ = "refresh_sessions"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    token_hash = Column(String(64), unique=True, nullable=False)
    family_id = Column(String(36), nullable=False, index=True)  # UUID shared by one login's tokens
    expires_at = Column(DateTime(timezone=True), nullable=False)
    revoked_at = Column(DateTime(timezone=True), nullable=True)
    replaced_by_id = Column(Integer, ForeignKey("refresh_sessions.id"), nullable=True)
    ip = Column(String(45), nullable=True)  # 45 chars fits IPv6
    user_agent = Column(String(255), nullable=True)
    created_at = created_at_column()


class LoginAttempt(Base):
    """A login attempt, used to block more than 5 failures per email and IP in 15 minutes."""

    __tablename__ = "login_attempts"
    __table_args__ = (Index("ix_login_attempts_email_ip_time", "email", "ip", "attempted_at"),)

    id = Column(Integer, primary_key=True)
    email = Column(String(255), nullable=False)
    ip = Column(String(45), nullable=False)
    success = Column(Boolean, nullable=False)
    attempted_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class AuditLog(Base):
    """An important action (login, verification, assignment, report change...)."""

    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)  # NULL: anonymous
    action = Column(String(50), nullable=False, index=True)
    entity_type = Column(String(50), nullable=True)
    entity_id = Column(Integer, nullable=True)
    details = Column(JSON, nullable=True)
    ip = Column(String(45), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False, index=True)
