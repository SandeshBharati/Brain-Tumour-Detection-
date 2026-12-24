"""Database tables (SQLAlchemy).

    users ──< patients ──< predictions
      └──────────────────────┘

A user (doctor/staff) adds patients; each prediction belongs to a patient
and records which user uploaded the scan.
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
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.orm import relationship

from database import Base

GENDERS = ("male", "female", "other")


class User(Base):
    """People who log in to the system. Passwords are stored only as hashes."""

    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(50), unique=True, nullable=False, index=True)
    email = Column(String(255), unique=True, nullable=False, index=True)
    hashed_password = Column(String(255), nullable=False)
    full_name = Column(String(100), nullable=False)
    is_active = Column(Boolean, nullable=False, server_default="true")  # disable instead of delete
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    patients = relationship("Patient", back_populates="creator")
    predictions = relationship("Prediction", back_populates="user")


class Patient(Base):
    """Patient details. Use made-up data for testing and demos."""

    __tablename__ = "patients"
    __table_args__ = (
        CheckConstraint(f"gender IN {GENDERS}", name="ck_patients_gender"),
    )

    id = Column(Integer, primary_key=True, index=True)
    patient_code = Column(String(20), unique=True, nullable=True)  # optional short ID, e.g. P-0001
    name = Column(String(100), nullable=False)
    date_of_birth = Column(Date, nullable=False)  # age is calculated from this
    gender = Column(String(10), nullable=False)   # one of GENDERS
    phone = Column(String(20), nullable=True)
    email = Column(String(255), nullable=True)
    notes = Column(Text, nullable=True)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    creator = relationship("User", back_populates="patients")
    predictions = relationship("Prediction", back_populates="patient")


class Prediction(Base):
    """One model result for one uploaded MRI image."""

    __tablename__ = "predictions"

    id = Column(Integer, primary_key=True, index=True)
    # Nullable for now so the current /predict endpoint keeps working;
    # make these required once login and patient selection are added.
    patient_id = Column(Integer, ForeignKey("patients.id"), nullable=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    original_filename = Column(String(255), nullable=False)
    stored_filename = Column(String(255), nullable=False, unique=True)
    predicted_class = Column(String(50), nullable=False)
    confidence = Column(Float, nullable=False)
    probabilities = Column(JSON, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    patient = relationship("Patient", back_populates="predictions")
    user = relationship("User", back_populates="predictions")
