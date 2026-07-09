"""Make action idempotency keys unique

Revision ID: 02_unique_action_idempotency
Revises: 00ece6f965b3
Create Date: 2026-07-06 23:59:00.000000

"""
from typing import Sequence, Union

from alembic import op

revision: str = "02_unique_action_idempotency"
down_revision: Union[str, None] = "00ece6f965b3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.drop_index("ix_durable_action_history_idempotency_key", table_name="durable_action_history")
    op.create_index(
        "ix_durable_action_history_idempotency_key",
        "durable_action_history",
        ["idempotency_key"],
        unique=True,
    )


def downgrade() -> None:
    op.drop_index("ix_durable_action_history_idempotency_key", table_name="durable_action_history")
    op.create_index(
        "ix_durable_action_history_idempotency_key",
        "durable_action_history",
        ["idempotency_key"],
        unique=False,
    )
