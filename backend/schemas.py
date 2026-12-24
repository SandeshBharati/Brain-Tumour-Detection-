"""API response formats (Pydantic)."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class PredictionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    patient_id: int | None = None
    user_id: int | None = None
    original_filename: str
    stored_filename: str
    predicted_class: str
    confidence: float
    probabilities: dict[str, float]
    created_at: datetime


# ---------- Authentication ----------
from datetime import date  # noqa: E402
from typing import Literal  # noqa: E402

from pydantic import Field, field_validator  # noqa: E402

EMAIL_PATTERN = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"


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
    phone: str | None = Field(default=None, max_length=20)


class DoctorRegister(_AccountFields):
    license_number: str = Field(min_length=3, max_length=50)
    specialization: str | None = Field(default=None, max_length=100)
    phone: str | None = Field(default=None, max_length=20)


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
