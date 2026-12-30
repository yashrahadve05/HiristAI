"""Allow a completed erasure to retain its original request identifier."""

import sqlalchemy as sa
from alembic import op

revision = "0026_erasure_request_history"
down_revision = "0025_account_erasure_progress"


def upgrade():
    op.drop_constraint(
        "account_erasure_requests_profile_id_fkey", "account_erasure_requests", type_="foreignkey"
    )


def downgrade():
    if op.get_bind().scalar(sa.text(
        "SELECT EXISTS (SELECT 1 FROM account_erasure_requests r "
        "LEFT JOIN candidate_profiles p ON p.id = r.profile_id WHERE p.id IS NULL)"
    )):
        raise RuntimeError("Erasure requests are retained after profile removal. Use forward recovery.")
    op.create_foreign_key(
        "account_erasure_requests_profile_id_fkey", "account_erasure_requests",
        "candidate_profiles", ["profile_id"], ["id"],
    )
