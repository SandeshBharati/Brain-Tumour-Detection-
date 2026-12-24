"""Make predictions.patient_id and predictions.user_id required.

/predict now always records the patient and the uploading user. Stops if any
existing prediction is missing either value (nothing is invented or deleted).

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-24
"""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    missing = op.get_bind().execute(
        sa.text("SELECT count(*) FROM predictions WHERE patient_id IS NULL OR user_id IS NULL")
    ).scalar()
    if missing:
        raise RuntimeError(
            f"{missing} predictions have no patient or uploader; assign them before making "
            "these columns required. Migration stopped, nothing changed."
        )
    op.alter_column("predictions", "patient_id", existing_type=sa.Integer(), nullable=False)
    op.alter_column("predictions", "user_id", existing_type=sa.Integer(), nullable=False)


def downgrade() -> None:
    op.alter_column("predictions", "user_id", existing_type=sa.Integer(), nullable=True)
    op.alter_column("predictions", "patient_id", existing_type=sa.Integer(), nullable=True)
