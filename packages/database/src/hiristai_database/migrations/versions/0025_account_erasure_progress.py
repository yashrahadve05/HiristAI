"""Track leased erasure progress and index replay receipt retention."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0025_account_erasure_progress"
down_revision = "0024_account_erasure_requests"


def upgrade():
    for column in (
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True)),
        sa.Column("claim_token", sa.Uuid()),
        sa.Column("claim_expires_at", sa.DateTime(timezone=True)),
        sa.Column("attempt_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("failure_code", sa.String(48)),
        sa.Column("completed_steps", JSONB(), server_default="[]", nullable=False),
    ):
        op.add_column("account_erasure_requests", column)
    op.create_index("ix_clerk_webhook_receipts_processed_at", "clerk_webhook_receipts", ["processed_at"])


def downgrade():
    if op.get_bind().scalar(sa.text(
        "SELECT EXISTS (SELECT 1 FROM account_erasure_requests WHERE attempt_count > 0 OR completed_at IS NOT NULL)"
    )):
        raise RuntimeError("Erasure progress exists. Use forward recovery.")
    op.drop_index("ix_clerk_webhook_receipts_processed_at", table_name="clerk_webhook_receipts")
    for name in (
        "completed_steps", "failure_code", "attempt_count", "claim_expires_at",
        "claim_token", "next_attempt_at", "completed_at",
    ):
        op.drop_column("account_erasure_requests", name)
