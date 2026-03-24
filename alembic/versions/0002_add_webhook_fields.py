from __future__ import annotations

import sqlalchemy as sa
from alembic import op


revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("payments", sa.Column("webhook_status", sa.String(length=16), nullable=True))
    op.add_column("payments", sa.Column("webhook_sent_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("payments", "webhook_sent_at")
    op.drop_column("payments", "webhook_status")

