"""Add medical_reports.finalized_at (when the report was made final).

Existing rows are not changed: reports finalised before this migration keep NULL,
because their real finalisation date was never recorded.

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-25
"""

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("medical_reports", sa.Column("finalized_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("medical_reports", "finalized_at")
