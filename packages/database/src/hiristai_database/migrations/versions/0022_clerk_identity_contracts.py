"""Add nullable Clerk identity fields and durable webhook delivery receipts."""

import sqlalchemy as sa
from alembic import op

revision = "0022_clerk_identity_contracts"
down_revision = "0021_remote_feed_india"
branch_labels = None
depends_on = None

IDENTITY_COLUMNS = (
    "first_name",
    "last_name",
    "email_verified",
    "clerk_created_at",
    "clerk_updated_at",
    "clerk_event_timestamp",
    "last_synced_at",
)


def upgrade():
    op.add_column(
        "candidate_profiles", sa.Column("first_name", sa.String(), nullable=True)
    )
    op.add_column(
        "candidate_profiles", sa.Column("last_name", sa.String(), nullable=True)
    )
    op.add_column(
        "candidate_profiles", sa.Column("email_verified", sa.Boolean(), nullable=True)
    )
    op.add_column(
        "candidate_profiles",
        sa.Column("clerk_created_at", sa.BigInteger(), nullable=True),
    )
    op.add_column(
        "candidate_profiles",
        sa.Column("clerk_updated_at", sa.BigInteger(), nullable=True),
    )
    op.add_column(
        "candidate_profiles",
        sa.Column("clerk_event_timestamp", sa.BigInteger(), nullable=True),
    )
    op.add_column(
        "candidate_profiles",
        sa.Column("last_synced_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_table(
        "clerk_webhook_receipts",
        sa.Column("delivery_id", sa.String(255), primary_key=True),
        sa.Column("event_type", sa.String(32), nullable=False),
        sa.Column("clerk_id", sa.String(255), nullable=False),
        sa.Column("event_timestamp", sa.BigInteger(), nullable=False),
        sa.Column("object_updated_at", sa.BigInteger(), nullable=True),
        sa.Column("outcome", sa.String(24), nullable=False),
        sa.Column("identity_hash", sa.String(64), nullable=True),
        sa.Column("diagnostic_code", sa.String(64), nullable=True),
        sa.Column(
            "processed_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "event_type IN ('user.created', 'user.updated', 'user.deleted')",
            name="ck_clerk_receipt_event_type",
        ),
        sa.CheckConstraint(
            "outcome IN ('applied', 'ignored_stale', 'ignored_deleted', "
            "'ignored_unchanged', 'needs_reconciliation')",
            name="ck_clerk_receipt_outcome",
        ),
        sa.CheckConstraint("event_timestamp >= 0", name="ck_clerk_receipt_timestamp"),
        sa.CheckConstraint(
            "object_updated_at IS NULL OR object_updated_at >= 0",
            name="ck_clerk_receipt_object_timestamp",
        ),
        sa.CheckConstraint(
            "identity_hash IS NULL OR length(identity_hash) = 64",
            name="ck_clerk_receipt_identity_hash",
        ),
    )
    op.create_index(
        "ix_clerk_webhook_receipts_clerk_id", "clerk_webhook_receipts", ["clerk_id"]
    )


def downgrade():
    # An application rollback can keep this additive schema without losing sync history.
    receipts = sa.table("clerk_webhook_receipts", sa.column("delivery_id"))
    profiles = sa.table(
        "candidate_profiles", *(sa.column(name) for name in IDENTITY_COLUMNS)
    )
    populated = sa.or_(*(profiles.c[name].is_not(None) for name in IDENTITY_COLUMNS))
    connection = op.get_bind()
    # Keep concurrent writes from racing the data-preservation check and DDL.
    connection.execute(
        sa.text(
            "LOCK TABLE candidate_profiles, clerk_webhook_receipts "
            "IN ACCESS EXCLUSIVE MODE"
        )
    )
    if (
        connection.execute(sa.select(receipts.c.delivery_id).limit(1)).first()
        or connection.execute(
            sa.select(sa.literal(1)).select_from(profiles).where(populated).limit(1)
        ).first()
    ):
        raise RuntimeError(
            "Retain Clerk identity data and webhook receipts before downgrading."
        )
    op.drop_index(
        "ix_clerk_webhook_receipts_clerk_id", table_name="clerk_webhook_receipts"
    )
    op.drop_table("clerk_webhook_receipts")
    for name in reversed(IDENTITY_COLUMNS):
        op.drop_column("candidate_profiles", name)
