"""Persistence for Clerk synchronization; the caller owns the transaction."""

from hiristai_database.models import ClerkWebhookReceipt, Profile
from hiristai_database.repositories import lock_profile
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session


class ClerkWebhookRepository:
    def __init__(self, db: Session):
        self.db = db

    def lock_profile(self, clerk_id: str) -> Profile:
        # Share the onboarding upsert and row lock so both paths keep one UUID.
        return lock_profile(self.db, clerk_id)

    def receipt(self, delivery_id: str) -> ClerkWebhookReceipt | None:
        return self.db.get(ClerkWebhookReceipt, delivery_id)

    def add_receipt(self, receipt: ClerkWebhookReceipt) -> bool:
        # The global delivery key also protects against concurrent reuse across
        # different subjects, which do not share a profile row lock.
        inserted = self.db.scalar(
            insert(ClerkWebhookReceipt)
            .values(
                delivery_id=receipt.delivery_id,
                event_type=receipt.event_type,
                clerk_id=receipt.clerk_id,
                event_timestamp=receipt.event_timestamp,
                object_updated_at=receipt.object_updated_at,
                outcome=receipt.outcome,
                identity_hash=receipt.identity_hash,
                diagnostic_code=receipt.diagnostic_code,
            )
            .on_conflict_do_nothing(index_elements=["delivery_id"])
            .returning(ClerkWebhookReceipt.delivery_id)
        )
        return inserted is not None
