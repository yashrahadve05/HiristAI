"""Track accounts awaiting erasure after verified identity deletion."""

import sqlalchemy as sa
from alembic import op

revision = "0024_account_erasure_requests"
down_revision = "0023_candidate_consent"


def upgrade():
    op.create_table(
        "account_erasure_requests",
        sa.Column("profile_id", sa.Uuid(), sa.ForeignKey("candidate_profiles.id"), primary_key=True),
        sa.Column("requested_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )


def downgrade():
    if op.get_bind().scalar(sa.text("SELECT EXISTS (SELECT 1 FROM account_erasure_requests)")):
        raise RuntimeError("Account erasure requests exist. Use forward recovery.")
    op.drop_table("account_erasure_requests")
