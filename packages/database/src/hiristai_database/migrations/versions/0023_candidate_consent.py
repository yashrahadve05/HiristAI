"""Record candidate policy choices with version and timestamp."""

import sqlalchemy as sa
from alembic import op

revision = "0023_candidate_consent"
down_revision = "0022_clerk_identity_contracts"


def upgrade():
    op.create_table(
        "candidate_consent_events",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "profile_id", sa.Uuid(), sa.ForeignKey("candidate_profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("version", sa.String(120), nullable=False),
        sa.Column("granted", sa.Boolean(), nullable=False),
        sa.Column("recorded_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("kind IN ('terms', 'privacy', 'ai')", name="ck_candidate_consent_kind"),
    )
    op.create_index("ix_candidate_consent_lookup", "candidate_consent_events", ["profile_id", "kind", "id"])


def downgrade():
    if op.get_bind().scalar(sa.text("SELECT EXISTS (SELECT 1 FROM candidate_consent_events)")):
        raise RuntimeError("Candidate consent history exists. Use forward recovery.")
    op.drop_table("candidate_consent_events")
