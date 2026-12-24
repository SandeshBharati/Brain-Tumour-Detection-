"""Roles and authentication: user roles, doctor profiles, assignments, reports,
refresh sessions, login attempts and audit logs.

Existing rows are kept. predictions.patient_id / user_id stay optional here so
the current /predict endpoint keeps working; a later migration makes them
required together with the authenticated /predict.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-24
"""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def count(sql: str) -> int:
    return op.get_bind().execute(sa.text(sql)).scalar()


def created_at():
    return sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False)


def updated_at():
    return sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False)


def upgrade() -> None:
    # Safety check: a required role column cannot be added to existing users
    # without inventing a role for them. Stop instead (nothing is changed).
    existing_users = count("SELECT count(*) FROM users")
    if existing_users:
        raise RuntimeError(
            f"users has {existing_users} rows; decide their roles before adding the required "
            "role column. Migration stopped, nothing changed."
        )

    # users: role, updated_at, last_login_at
    op.add_column("users", sa.Column("role", sa.String(10), nullable=False))
    op.add_column("users", sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("users", updated_at())
    op.create_check_constraint("ck_users_role", "users", "role IN ('admin', 'doctor', 'patient')")

    # patients: link to the patient's own account; creator becomes optional
    op.add_column("patients", sa.Column("user_id", sa.Integer(), nullable=True))
    op.create_unique_constraint("patients_user_id_key", "patients", ["user_id"])
    op.create_foreign_key("patients_user_id_fkey", "patients", "users", ["user_id"], ["id"])
    op.alter_column("patients", "created_by", existing_type=sa.Integer(), nullable=True)

    op.create_table(
        "doctors",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("specialization", sa.String(100), nullable=True),
        sa.Column("license_number", sa.String(50), nullable=False),
        sa.Column("phone", sa.String(20), nullable=True),
        sa.Column("verification_status", sa.String(10), server_default="pending", nullable=False),
        sa.Column("verified_by", sa.Integer(), nullable=True),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        created_at(),
        updated_at(),
        sa.PrimaryKeyConstraint("id", name="doctors_pkey"),
        sa.UniqueConstraint("user_id", name="doctors_user_id_key"),
        sa.UniqueConstraint("license_number", name="doctors_license_number_key"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="doctors_user_id_fkey"),
        sa.ForeignKeyConstraint(["verified_by"], ["users.id"], name="doctors_verified_by_fkey"),
        sa.CheckConstraint(
            "verification_status IN ('pending', 'approved', 'rejected')",
            name="ck_doctors_verification_status",
        ),
    )

    op.create_table(
        "doctor_patients",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("doctor_id", sa.Integer(), nullable=False),
        sa.Column("patient_id", sa.Integer(), nullable=False),
        sa.Column("assigned_by", sa.Integer(), nullable=False),
        sa.Column("assigned_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id", name="doctor_patients_pkey"),
        sa.UniqueConstraint("doctor_id", "patient_id", name="uq_doctor_patients_doctor_patient"),
        sa.ForeignKeyConstraint(["doctor_id"], ["doctors.id"], name="doctor_patients_doctor_id_fkey"),
        sa.ForeignKeyConstraint(["patient_id"], ["patients.id"], name="doctor_patients_patient_id_fkey"),
        sa.ForeignKeyConstraint(["assigned_by"], ["users.id"], name="doctor_patients_assigned_by_fkey"),
    )
    op.create_index("ix_doctor_patients_patient_id", "doctor_patients", ["patient_id"])

    op.create_table(
        "medical_reports",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("prediction_id", sa.Integer(), nullable=False),
        sa.Column("patient_id", sa.Integer(), nullable=False),
        sa.Column("doctor_id", sa.Integer(), nullable=False),
        sa.Column("observations", sa.Text(), nullable=True),
        sa.Column("diagnosis_notes", sa.Text(), nullable=True),
        sa.Column("recommendations", sa.Text(), nullable=True),
        sa.Column("status", sa.String(10), server_default="draft", nullable=False),
        created_at(),
        updated_at(),
        sa.PrimaryKeyConstraint("id", name="medical_reports_pkey"),
        sa.UniqueConstraint("prediction_id", name="medical_reports_prediction_id_key"),
        sa.ForeignKeyConstraint(["prediction_id"], ["predictions.id"], name="medical_reports_prediction_id_fkey"),
        sa.ForeignKeyConstraint(["patient_id"], ["patients.id"], name="medical_reports_patient_id_fkey"),
        sa.ForeignKeyConstraint(["doctor_id"], ["doctors.id"], name="medical_reports_doctor_id_fkey"),
        sa.CheckConstraint("status IN ('draft', 'final')", name="ck_medical_reports_status"),
    )
    op.create_index("ix_medical_reports_patient_id", "medical_reports", ["patient_id"])
    op.create_index("ix_medical_reports_doctor_id", "medical_reports", ["doctor_id"])

    op.create_table(
        "refresh_sessions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("family_id", sa.String(36), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("replaced_by_id", sa.Integer(), nullable=True),
        sa.Column("ip", sa.String(45), nullable=True),
        sa.Column("user_agent", sa.String(255), nullable=True),
        created_at(),
        sa.PrimaryKeyConstraint("id", name="refresh_sessions_pkey"),
        sa.UniqueConstraint("token_hash", name="refresh_sessions_token_hash_key"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="refresh_sessions_user_id_fkey"),
        sa.ForeignKeyConstraint(
            ["replaced_by_id"], ["refresh_sessions.id"], name="refresh_sessions_replaced_by_id_fkey"
        ),
    )
    op.create_index("ix_refresh_sessions_user_id", "refresh_sessions", ["user_id"])
    op.create_index("ix_refresh_sessions_family_id", "refresh_sessions", ["family_id"])

    op.create_table(
        "login_attempts",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("email", sa.String(255), nullable=False),
        sa.Column("ip", sa.String(45), nullable=False),
        sa.Column("success", sa.Boolean(), nullable=False),
        sa.Column("attempted_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id", name="login_attempts_pkey"),
    )
    op.create_index("ix_login_attempts_email_ip_time", "login_attempts", ["email", "ip", "attempted_at"])

    op.create_table(
        "audit_logs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=True),
        sa.Column("action", sa.String(50), nullable=False),
        sa.Column("entity_type", sa.String(50), nullable=True),
        sa.Column("entity_id", sa.Integer(), nullable=True),
        sa.Column("details", sa.JSON(), nullable=True),
        sa.Column("ip", sa.String(45), nullable=True),
        created_at(),
        sa.PrimaryKeyConstraint("id", name="audit_logs_pkey"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="audit_logs_user_id_fkey"),
    )
    op.create_index("ix_audit_logs_user_id", "audit_logs", ["user_id"])
    op.create_index("ix_audit_logs_action", "audit_logs", ["action"])
    op.create_index("ix_audit_logs_created_at", "audit_logs", ["created_at"])


def downgrade() -> None:
    # Safety check: created_by was required before; it can only become required
    # again if no patient is missing it (self-registered patients would be).
    missing_creator = count("SELECT count(*) FROM patients WHERE created_by IS NULL")
    if missing_creator:
        raise RuntimeError(
            f"{missing_creator} patients have no created_by; cannot downgrade without losing "
            "that information. Downgrade stopped, nothing changed."
        )

    op.drop_table("audit_logs")
    op.drop_table("login_attempts")
    op.drop_table("refresh_sessions")
    op.drop_table("medical_reports")
    op.drop_table("doctor_patients")
    op.drop_table("doctors")

    op.alter_column("patients", "created_by", existing_type=sa.Integer(), nullable=False)
    op.drop_constraint("patients_user_id_fkey", "patients", type_="foreignkey")
    op.drop_constraint("patients_user_id_key", "patients", type_="unique")
    op.drop_column("patients", "user_id")

    op.drop_constraint("ck_users_role", "users", type_="check")
    op.drop_column("users", "updated_at")
    op.drop_column("users", "last_login_at")
    op.drop_column("users", "role")
