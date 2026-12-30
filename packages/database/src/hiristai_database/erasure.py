"""Database-side removal of one disabled candidate and their dependent records."""

from uuid import UUID

from sqlalchemy import delete, or_, select
from sqlalchemy.orm import Session

from .job_models import OutboxEvent
from .models import IntegrationConnection, Profile, Upload


def remove_candidate_records(db: Session, profile_id: UUID) -> None:
    profile = db.get(Profile, profile_id, with_for_update=True)
    if profile is None:
        return
    if not profile.deleted:
        raise ValueError("Candidate must be disabled before erasure.")
    # Provider-specific cleanup must acknowledge credential handling separately.
    if db.scalar(select(IntegrationConnection.id).where(
        IntegrationConnection.profile_id == profile_id
    ).limit(1)) is not None:
        raise ValueError("Connected services must be removed before candidate data.")

    clerk_id = profile.clerk_id
    profile.resume_id = None
    db.flush()
    db.execute(delete(Upload).where(Upload.profile_id == profile_id))
    db.execute(delete(OutboxEvent).where(or_(
        OutboxEvent.payload["profile_id"].as_string() == str(profile_id),
        OutboxEvent.payload["clerk_id"].as_string() == clerk_id,
        (OutboxEvent.aggregate_type == "profile") & (OutboxEvent.aggregate_id == str(profile_id)),
    )))
    db.delete(profile)
    db.flush()
    # A different PK fences old foreign-key writes while the Clerk subject blocks
    # reprovisioning from stale sessions, events or reconciliation.
    db.add(Profile(clerk_id=clerk_id, deleted=True))
    db.flush()
