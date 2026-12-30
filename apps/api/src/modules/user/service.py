"""Transactional projection of Gateway-verified Clerk user events."""

import json
from datetime import UTC, datetime
from hashlib import sha256

from hiristai_database.models import AccountErasureRequest, ClerkWebhookOutcome, ClerkWebhookReceipt, Profile
from sqlalchemy.orm import Session, sessionmaker

from .repository import ClerkWebhookRepository
from .schemas import ClerkUserData, ClerkUserEvent


class WebhookDeliveryConflict(Exception):
    """A previously committed delivery ID was reused for a different event."""


def synchronize_clerk_user(
    sessions: sessionmaker[Session], event: ClerkUserEvent, delivery_id: str
) -> ClerkWebhookOutcome:
    fingerprint = sha256(
        json.dumps(
            event.data.model_dump(mode="json", exclude_unset=True),
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    ).hexdigest()
    with sessions.begin() as db:
        repository = ClerkWebhookRepository(db)
        receipt = repository.receipt(delivery_id)
        if receipt is not None:
            return replay_outcome(receipt, event, fingerprint)
        profile = repository.lock_profile(event.data.id)
        # Another transaction may have finished this delivery while we waited.
        receipt = repository.receipt(delivery_id)
        if receipt is not None:
            return replay_outcome(receipt, event, fingerprint)

        outcome, diagnostic = apply_clerk_event(profile, event, delivery_id)
        if event.type == "user.deleted" and outcome == ClerkWebhookOutcome.APPLIED:
            db.add(AccountErasureRequest(profile_id=profile.id))
        recorded = repository.add_receipt(
            ClerkWebhookReceipt(
                delivery_id=delivery_id,
                event_type=event.type,
                clerk_id=event.data.id,
                event_timestamp=event.timestamp,
                object_updated_at=event.data.updated_at,
                outcome=outcome,
                identity_hash=fingerprint,
                diagnostic_code=diagnostic,
            )
        )
        if not recorded:
            # A concurrent different subject claimed this delivery. Roll back
            # provisioning and all identity changes rather than acknowledge it.
            raise WebhookDeliveryConflict()
    # sessions.begin() has committed before the route can acknowledge delivery.
    return outcome


def replay_outcome(
    receipt: ClerkWebhookReceipt, event: ClerkUserEvent, fingerprint: str
) -> ClerkWebhookOutcome:
    if (
        receipt.clerk_id != event.data.id
        or receipt.event_type != event.type
        or receipt.event_timestamp != event.timestamp
        or receipt.object_updated_at != event.data.updated_at
        or receipt.identity_hash != fingerprint
    ):
        raise WebhookDeliveryConflict()
    return ClerkWebhookOutcome(receipt.outcome)


def identity_values(data: ClerkUserData) -> dict[str, str | int | bool | None]:
    values: dict[str, str | int | bool | None] = {}
    for source, column in (
        ("first_name", "first_name"),
        ("last_name", "last_name"),
        ("created_at", "clerk_created_at"),
    ):
        if source in data.model_fields_set:
            values[column] = getattr(data, source)
    if {"primary_email_address_id", "email_addresses"} & data.model_fields_set:
        primary = next(
            (e for e in data.email_addresses if e.id == data.primary_email_address_id),
            None,
        )
        values["email"] = primary.email_address if primary else None
        verification = primary.verification if primary else None
        values["email_verified"] = (
            verification.status == "verified" if verification else None
        )
    return values


def apply_clerk_event(
    profile: Profile, event: ClerkUserEvent, delivery_id: str
) -> tuple[ClerkWebhookOutcome, str | None]:
    if profile.deleted:
        return ClerkWebhookOutcome.IGNORED_DELETED, None

    if event.type == "user.deleted":
        profile.deleted = True
        profile.clerk_event_timestamp = event.timestamp
        profile.last_synced_at = datetime.now(UTC)
        return ClerkWebhookOutcome.APPLIED, None

    changed_at = (
        event.data.updated_at if event.data.updated_at is not None else event.timestamp
    )
    incoming_version = (changed_at, event.timestamp)
    stored_version = None
    if profile.clerk_event_timestamp is not None:
        stored_version = (
            profile.clerk_updated_at
            if profile.clerk_updated_at is not None
            else profile.clerk_event_timestamp,
            profile.clerk_event_timestamp,
        )
    elif profile.event_id:
        # Pre-0022 rows have no event clock. Do not invent one: an equal object
        # clock is ambiguous regardless of the incoming event's timestamp.
        if changed_at < profile.event_time:
            return ClerkWebhookOutcome.IGNORED_STALE, None
        if changed_at == profile.event_time:
            stored_version = incoming_version

    if stored_version is not None and incoming_version < stored_version:
        return ClerkWebhookOutcome.IGNORED_STALE, None

    values = identity_values(event.data)
    if event.data.primary_email_address_id is not None and not any(
        email.id == event.data.primary_email_address_id
        for email in event.data.email_addresses
    ):
        return ClerkWebhookOutcome.NEEDS_RECONCILIATION, "PRIMARY_EMAIL_MISSING"

    if stored_version == incoming_version:
        if all(getattr(profile, key) == value for key, value in values.items()):
            return ClerkWebhookOutcome.IGNORED_UNCHANGED, None
        # Svix IDs are opaque deduplication keys, never an ordering tie-breaker.
        return ClerkWebhookOutcome.NEEDS_RECONCILIATION, "IDENTITY_VERSION_CONFLICT"

    for key, value in values.items():
        setattr(profile, key, value)
    profile.clerk_updated_at = event.data.updated_at
    profile.clerk_event_timestamp = event.timestamp
    profile.last_synced_at = datetime.now(UTC)
    # Keep the old projection metadata usable by an application rollback.
    profile.event_time = changed_at
    profile.event_id = ("1:" if event.type == "user.updated" else "0:") + delivery_id
    return ClerkWebhookOutcome.APPLIED, None
