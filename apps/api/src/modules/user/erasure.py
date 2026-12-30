"""Durable erasure progress and read-only rollout diagnostics."""

import json
import os
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from tempfile import NamedTemporaryFile
from uuid import UUID, uuid4

from dotenv import load_dotenv
from hiristai_database.engine import application_engine, make_sessions
from hiristai_database.models import AccountErasureRequest, ClerkWebhookReceipt, Profile
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from .config import database_url

ERASURE_TARGET = timedelta(hours=24)
RECEIPT_RETENTION = timedelta(days=30)
AUDIT_RETENTION = timedelta(days=90)
REQUIRED_STEPS = frozenset({"credentials", "private_files", "candidate_data", "restore_ledger"})
FAILURE_CODES = frozenset({"provider_unconfirmed", "storage_unavailable", "database_unavailable", "restore_ledger_unavailable"})


@dataclass(frozen=True)
class ErasureClaim:
    profile_id: UUID
    token: UUID
    completed_steps: frozenset[str]


@dataclass(frozen=True)
class RestoreDeletion:
    profile_id: UUID
    clerk_id: str
    verified_at: datetime


def retain_restore_deletion(directory: Path, entry: RestoreDeletion) -> Path:
    """Atomically append an immutable record to an operator-provisioned ledger directory."""
    if not entry.clerk_id.startswith("user_") or entry.verified_at.tzinfo is None:
        raise ValueError("Invalid restore ledger identity or timestamp.")
    target = directory / f"{entry.profile_id}.json"
    encoded = {
        "profile_id": str(entry.profile_id),
        "clerk_id": entry.clerk_id,
        "verified_at": entry.verified_at.isoformat(),
    }
    temp_path = None
    try:
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=directory, delete=False) as temp:
            temp_path = Path(temp.name)
            json.dump(encoded, temp)
            temp.flush()
            os.fsync(temp.fileno())
        try:
            os.link(temp_path, target)
        except FileExistsError:
            pass
        if read_restore_deletion(target) != entry:
            raise ValueError("The restore ledger already contains a different deletion.")
    finally:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)
    return target


def read_restore_deletion(path: Path) -> RestoreDeletion:
    record = json.loads(path.read_text(encoding="utf-8"))
    if set(record) != {"profile_id", "clerk_id", "verified_at"}:
        raise ValueError("Invalid restore ledger record.")
    profile_id = UUID(record["profile_id"])
    clerk_id = record["clerk_id"]
    when = datetime.fromisoformat(record["verified_at"])
    if (
        path.stem != str(profile_id)
        or not isinstance(clerk_id, str)
        or not clerk_id.startswith("user_")
        or when.tzinfo is None
    ):
        raise ValueError("Invalid restore ledger identity or timestamp.")
    return RestoreDeletion(profile_id, clerk_id, when)


def replay_restore_deletion(db: Session, entry: RestoreDeletion) -> None:
    """Replay one record from the independently retained restore ledger while offline."""
    db.execute(insert(Profile).values(
        id=entry.profile_id, clerk_id=entry.clerk_id, deleted=True
    ).on_conflict_do_nothing())
    profile = db.scalar(
        select(Profile).where(Profile.clerk_id == entry.clerk_id).with_for_update()
    )
    if profile is None:
        raise ValueError("Restore identity does not match the erasure ledger.")
    if profile.id != entry.profile_id:
        if profile.deleted:
            return
        raise ValueError("Restore identity does not match the erasure ledger.")
    profile.deleted = True
    if db.get(AccountErasureRequest, profile.id) is None:
        db.add(AccountErasureRequest(profile_id=profile.id, requested_at=entry.verified_at))


def claim_erasure(db: Session, profile_id: UUID, now: datetime) -> ErasureClaim | None:
    request = db.scalar(
        select(AccountErasureRequest)
        .join(Profile, Profile.id == AccountErasureRequest.profile_id)
        .where(
            AccountErasureRequest.profile_id == profile_id,
            Profile.deleted.is_(True),
            AccountErasureRequest.completed_at.is_(None),
        )
        .with_for_update(of=AccountErasureRequest)
    )
    if request is None or (request.next_attempt_at and request.next_attempt_at > now):
        return None
    if request.claim_expires_at and request.claim_expires_at > now:
        return None
    token = uuid4()
    request.claim_token = token
    request.claim_expires_at = now + timedelta(minutes=5)
    request.attempt_count += 1
    request.failure_code = None
    return ErasureClaim(profile_id, token, frozenset(request.completed_steps))


def require_current_erasure(db: Session, claim: ErasureClaim, now: datetime) -> AccountErasureRequest:
    current = db.get(AccountErasureRequest, claim.profile_id, with_for_update=True, populate_existing=True)
    if (
        current is None
        or current.completed_at is not None
        or current.claim_token != claim.token
        or current.claim_expires_at is None
        or current.claim_expires_at <= now
    ):
        raise ValueError("Erasure claim is no longer current.")
    return current


def remove_candidate_data(db: Session, claim: ErasureClaim, now: datetime) -> None:
    from hiristai_database.erasure import remove_candidate_records

    current = require_current_erasure(db, claim, now)
    if not (REQUIRED_STEPS - {"candidate_data"}) <= set(current.completed_steps):
        raise ValueError("Files, credentials, and the restore ledger must be confirmed first.")
    remove_candidate_records(db, claim.profile_id)
    if not record_erasure_progress(db, claim, now, step="candidate_data"):
        raise ValueError("Candidate data cleanup could not be finalized.")


def remove_connected_services(db: Session, claim: ErasureClaim, now: datetime) -> bool:
    from src.modules.integrations.application.integration_service import remove_erasure_connection

    require_current_erasure(db, claim, now)
    if not remove_erasure_connection(db, claim.profile_id):
        return False
    return record_erasure_progress(db, claim, now, step="credentials")


def record_erasure_progress(
    db: Session,
    claim: ErasureClaim,
    now: datetime,
    *,
    step: str | None = None,
    failure: str | None = None,
) -> bool:
    if (step in REQUIRED_STEPS) == (failure in FAILURE_CODES) or (
        step is not None and failure is not None
    ):
        raise ValueError("Record one valid erasure step or failure.")
    request = db.get(AccountErasureRequest, claim.profile_id, with_for_update=True)
    if (
        request is None
        or request.completed_at is not None
        or request.claim_token != claim.token
        or request.claim_expires_at is None
        or request.claim_expires_at <= now
    ):
        return False
    if failure is not None:
        request.failure_code = failure
        request.next_attempt_at = now + timedelta(minutes=min(60, 2 ** min(request.attempt_count, 6)))
        request.claim_token = None
        request.claim_expires_at = None
    elif step is not None:
        completed = set(request.completed_steps) | {step}
        request.completed_steps = sorted(completed)
        if completed == REQUIRED_STEPS:
            request.completed_at = now
            request.next_attempt_at = None
            request.claim_token = None
            request.claim_expires_at = None
    return True


def erasure_health(db: Session, now: datetime) -> dict[str, int]:
    pending = AccountErasureRequest.completed_at.is_(None)
    return {
        "pending": db.scalar(select(func.count()).select_from(AccountErasureRequest).where(pending)),
        "overdue": db.scalar(
            select(func.count()).select_from(AccountErasureRequest).where(
                pending, AccountErasureRequest.requested_at <= now - ERASURE_TARGET
            )
        ),
        "failed": db.scalar(
            select(func.count()).select_from(AccountErasureRequest).where(
                pending, AccountErasureRequest.failure_code.is_not(None)
            )
        ),
        "expired_receipts": db.scalar(
            select(func.count()).select_from(ClerkWebhookReceipt).where(
                ClerkWebhookReceipt.processed_at <= now - RECEIPT_RETENTION
            )
        ),
        "expired_completed_requests": db.scalar(
            select(func.count()).select_from(AccountErasureRequest).where(
                AccountErasureRequest.completed_at <= now - AUDIT_RETENTION
            )
        ),
    }


def prune_expired_erasure_metadata(db: Session, now: datetime) -> dict[str, int]:
    """Prune one bounded batch. Call only after the independent restore ledger is active."""
    receipt_ids = (
        select(ClerkWebhookReceipt.delivery_id)
        .where(ClerkWebhookReceipt.processed_at <= now - RECEIPT_RETENTION)
        .order_by(ClerkWebhookReceipt.processed_at, ClerkWebhookReceipt.delivery_id)
        .limit(100)
        .with_for_update(skip_locked=True)
    )
    completed_ids = (
        select(AccountErasureRequest.profile_id)
        .where(AccountErasureRequest.completed_at <= now - AUDIT_RETENTION)
        .order_by(AccountErasureRequest.completed_at, AccountErasureRequest.profile_id)
        .limit(100)
        .with_for_update(skip_locked=True)
    )
    return {
        "receipts": db.execute(
            delete(ClerkWebhookReceipt).where(ClerkWebhookReceipt.delivery_id.in_(receipt_ids))
        ).rowcount,
        "completed_requests": db.execute(
            delete(AccountErasureRequest).where(AccountErasureRequest.profile_id.in_(completed_ids))
        ).rowcount,
    }


def main() -> int:
    load_dotenv()
    try:
        engine = application_engine(database_url())
        try:
            with make_sessions(engine).begin() as db:
                result = erasure_health(db, datetime.now(UTC))
        finally:
            engine.dispose()
    except (RuntimeError, SQLAlchemyError):
        print(json.dumps({"status": "unavailable"}))
        return 2
    print(json.dumps(result))
    return int(any(result[key] for key in ("overdue", "failed", "expired_receipts", "expired_completed_requests")))


if __name__ == "__main__":
    raise SystemExit(main())
