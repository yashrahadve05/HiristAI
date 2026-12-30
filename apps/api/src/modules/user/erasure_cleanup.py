"""Run one cleanup step for a leased account. No task or API activates this runner."""

from datetime import datetime
from pathlib import Path

from botocore.exceptions import BotoCoreError, ClientError
from hirest_integrations.contracts import IntegrationAuthError
from hiristai_database.models import Profile
from sqlalchemy.orm import Session

from .erasure import (
    ErasureClaim,
    RestoreDeletion,
    record_erasure_progress,
    remove_candidate_data,
    remove_connected_services,
    require_current_erasure,
    retain_restore_deletion,
)
from .erasure_storage import remove_private_files


def advance_erasure(
    db: Session, claim: ErasureClaim, now: datetime, *,
    ledger_directory: Path, artifact_root: Path, storage, bucket: str,
) -> str:
    request = require_current_erasure(db, claim, now)
    steps = set(request.completed_steps)
    if "restore_ledger" not in steps:
        owner = db.get(Profile, claim.profile_id, with_for_update=True)
        if owner is None or not owner.deleted:
            raise ValueError("Candidate must be disabled before erasure.")
        try:
            retain_restore_deletion(
                ledger_directory, RestoreDeletion(owner.id, owner.clerk_id, request.requested_at)
            )
        except (OSError, ValueError):
            record_erasure_progress(db, claim, now, failure="restore_ledger_unavailable")
            return "retry"
        record_erasure_progress(db, claim, now, step="restore_ledger")
        return "pending"
    if "private_files" not in steps:
        try:
            complete = remove_private_files(db, claim, now, storage, bucket, artifact_root)
        except (BotoCoreError, ClientError, OSError, ValueError):
            record_erasure_progress(db, claim, now, failure="storage_unavailable")
            return "retry"
        if complete:
            record_erasure_progress(db, claim, now, step="private_files")
        return "pending"
    if "credentials" not in steps:
        try:
            remove_connected_services(db, claim, now)
        except IntegrationAuthError:
            record_erasure_progress(db, claim, now, failure="provider_unconfirmed")
            return "retry"
        return "pending"
    remove_candidate_data(db, claim, now)
    return "completed"
