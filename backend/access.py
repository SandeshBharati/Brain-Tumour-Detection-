"""Record-level access rules, kept in one place.

  admin    every patient, prediction and report (read only for clinical reports)
  doctor   only patients assigned to them, and those patients' predictions and reports
  patient  only their own patient record, predictions and *final* reports

A record the user may not see is answered with 404, so its existence is not revealed.
"""

from fastapi import HTTPException, status
from sqlalchemy import Select, select
from sqlalchemy.orm import Session

from db_models import DoctorPatient, MedicalReport, Patient, Prediction, User


def not_found(what: str = "Record") -> HTTPException:
    return HTTPException(status.HTTP_404_NOT_FOUND, f"{what} not found.")


def visible_patient_ids(user: User) -> Select | None:
    """A subquery of patient ids the user may see, or None for 'all' (admin)."""
    if user.role == "admin":
        return None
    if user.role == "doctor":
        return select(DoctorPatient.patient_id).where(DoctorPatient.doctor_id == user.doctor_profile.id)
    return select(Patient.id).where(Patient.user_id == user.id)


def restrict_to_visible(query: Select, patient_id_column, user: User) -> Select:
    ids = visible_patient_ids(user)
    return query if ids is None else query.where(patient_id_column.in_(ids))


def get_patient_or_404(db: Session, user: User, patient_id: int) -> Patient:
    patient = db.scalar(restrict_to_visible(select(Patient).where(Patient.id == patient_id), Patient.id, user))
    if patient is None:
        raise not_found("Patient")
    return patient


def get_prediction_or_404(db: Session, user: User, prediction_id: int) -> Prediction:
    query = select(Prediction).where(Prediction.id == prediction_id)
    prediction = db.scalar(restrict_to_visible(query, Prediction.patient_id, user))
    if prediction is None:
        raise not_found("Prediction")
    return prediction


def reports_query(user: User) -> Select:
    query = restrict_to_visible(select(MedicalReport), MedicalReport.patient_id, user)
    if user.role == "patient":  # drafts are the doctor's work in progress
        query = query.where(MedicalReport.status == "final")
    return query


def get_report_or_404(db: Session, user: User, report_id: int) -> MedicalReport:
    report = db.scalar(reports_query(user).where(MedicalReport.id == report_id))
    if report is None:
        raise not_found("Report")
    return report


def own_patient_or_404(db: Session, user: User) -> Patient:
    patient = db.scalar(select(Patient).where(Patient.user_id == user.id))
    if patient is None:
        raise not_found("Patient profile")
    return patient
