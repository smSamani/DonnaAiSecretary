"""Add reminders.delivered_at (proactive delivery marker)

Revision ID: 03_reminder_delivered_at
Revises: 71e708984e4f
Create Date: 2026-07-09

Adds a nullable delivery timestamp so the proactive reminder worker can mark a
reminder as sent exactly once without changing its status (Mark Done / Cancel
still apply after delivery). Additive and reversible.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "03_reminder_delivered_at"
down_revision: Union[str, None] = "71e708984e4f"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "reminders",
        sa.Column("delivered_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("reminders", "delivered_at")
