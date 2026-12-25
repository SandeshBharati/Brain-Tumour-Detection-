"""API response formats (Pydantic)."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict

AI_DISCLAIMER = (
    "AI prediction for clinical decision support only. "
    "It is not a confirmed medical diagnosis; a qualified doctor must review it."
)


class PredictionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    patient_id: int
    user_id: int
    original_filename: str
    stored_filename: str
    predicted_class: str
    confidence: float
    probabilities: dict[str, float]
    created_at: datetime
    disclaimer: str = AI_DISCLAIMER


# ---------- Authentication ----------
from datetime import date  # noqa: E402
from typing import Annotated, Literal  # noqa: E402

from pydantic import Field, field_validator  # noqa: E402

EMAIL_PATTERN = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"
# Nepali mobile numbers: 10 digits starting with 97 or 98.
NEPAL_PHONE_PATTERN = r"^9[78]\d{8}$"
NepalPhone = Annotated[str | None, Field(default=None, pattern=NEPAL_PHONE_PATTERN)]


class _AccountFields(BaseModel):
    username: str = Field(min_length=3, max_length=50, pattern=r"^[A-Za-z0-9_.-]+$")
    email: str = Field(max_length=255, pattern=EMAIL_PATTERN)
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=1, max_length=100)

    @field_validator("email")
    @classmethod
    def lower_email(cls, v: str) -> str:
        return v.strip().lower()


class PatientRegister(_AccountFields):
    date_of_birth: date
    gender: Literal["male", "female", "other"]
    phone: NepalPhone = None


class DoctorRegister(_AccountFields):
    license_number: str = Field(min_length=3, max_length=50)
    specialization: str | None = Field(default=None, max_length=100)
    phone: NepalPhone = None


class LoginRequest(BaseModel):
    email: str = Field(max_length=255)
    password: str = Field(max_length=128)

    @field_validator("email")
    @classmethod
    def lower_email(cls, v: str) -> str:
        return v.strip().lower()


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    email: str
    full_name: str
    role: str
    is_active: bool
    created_at: datetime


class AuthResponse(BaseModel):
    """Returned by login and refresh. Tokens are in HttpOnly cookies, never in the body;
    csrf_token is not secret from the page and must be sent back in X-CSRF-Token."""

    user: UserResponse
    csrf_token: str


# ---------- Patients, doctors, assignments ----------
class PatientResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int | None
    patient_code: str | None
    name: str
    date_of_birth: date
    gender: str
    phone: str | None
    email: str | None
    notes: str | None
    created_at: datetime
    updated_at: datetime


class PatientCreate(BaseModel):
    """Admin-created patient record (no login account)."""

    name: str = Field(min_length=1, max_length=100)
    date_of_birth: date
    gender: Literal["male", "female", "other"]
    patient_code: str | None = Field(default=None, max_length=20)
    phone: NepalPhone = None
    email: str | None = Field(default=None, max_length=255, pattern=EMAIL_PATTERN)
    notes: str | None = None


class PatientUpdate(BaseModel):
    """Admin edit of patient details; only the fields sent are changed."""

    name: str | None = Field(default=None, min_length=1, max_length=100)
    date_of_birth: date | None = None
    gender: Literal["male", "female", "other"] | None = None
    patient_code: str | None = Field(default=None, max_length=20)
    phone: NepalPhone = None
    email: str | None = Field(default=None, max_length=255, pattern=EMAIL_PATTERN)
    notes: str | None = None


class PatientSelfUpdate(BaseModel):
    """What a patient may change in their own profile."""

    name: str | None = Field(default=None, min_length=1, max_length=100)
    phone: NepalPhone = None


class DoctorResponse(BaseModel):
    id: int
    user_id: int
    username: str
    email: str
    full_name: str
    is_active: bool
    specialization: str | None
    license_number: str
    phone: str | None
    verification_status: str
    verified_at: datetime | None
    created_at: datetime


class AssignmentCreate(BaseModel):
    doctor_id: int
    patient_id: int


class AssignmentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    doctor_id: int
    patient_id: int
    assigned_by: int
    assigned_at: datetime


# ---------- Medical reports ----------
class ReportCreate(BaseModel):
    prediction_id: int
    observations: str | None = Field(default=None, max_length=10000)
    diagnosis_notes: str | None = Field(default=None, max_length=10000)
    recommendations: str | None = Field(default=None, max_length=10000)
    status: Literal["draft", "final"] = "draft"


class ReportUpdate(BaseModel):
    observations: str | None = Field(default=None, max_length=10000)
    diagnosis_notes: str | None = Field(default=None, max_length=10000)
    recommendations: str | None = Field(default=None, max_length=10000)
    status: Literal["draft", "final"] | None = None


class ReportResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    prediction_id: int
    patient_id: int
    doctor_id: int
    doctor_user_id: int  # lets the frontend tell whether the current doctor wrote it
    doctor_name: str
    observations: str | None
    diagnosis_notes: str | None
    recommendations: str | None
    status: str
    finalized_at: datetime | None
    created_at: datetime
    updated_at: datetime


# ---------- Dashboards and audit ----------
class AuditLogResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int | None
    action: str
    entity_type: str | None
    entity_id: int | None
    details: dict | None
    created_at: datetime


class AdminStats(BaseModel):
    doctors_total: int
    doctors_active: int
    doctors_inactive: int
    doctors_pending: int
    doctors_rejected: int
    patients_total: int
    predictions_total: int
    reports_total: int
    recent_activity: list[AuditLogResponse]


class RecentPatient(BaseModel):
    id: int
    name: str
    patient_code: str | None
    created_at: datetime
    updated_at: datetime
    # Scans by report state; all zero means the patient has no scans yet.
    pending_review: int
    draft_reports: int
    final_reports: int


class DoctorDashboard(BaseModel):
    """Assigned patients only. pending_review + draft_reports + completed_reports = total_predictions."""

    assigned_patients: int
    total_predictions: int
    pending_review: int  # scans with no report yet
    draft_reports: int
    recent_patients: list[RecentPatient]
    pending_reports: int  # predictions of assigned patients with no report or only a draft
    completed_reports: int  # final reports for assigned patients
    recent_predictions: list[PredictionResponse]


class ClassCount(BaseModel):
    predicted_class: str
    count: int


class DayCount(BaseModel):
    day: date
    count: int


class DoctorAnalytics(BaseModel):
    """Predictions of assigned patients per class and per day (Nepal time), both dates included."""

    date_from: date
    date_to: date
    total: int
    by_class: list[ClassCount]
    by_day: list[DayCount]  # every day in the range, including days with 0
