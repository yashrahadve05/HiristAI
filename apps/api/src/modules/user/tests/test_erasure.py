from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from hiristai_database.models import AccountErasureRequest, ClerkWebhookReceipt, Profile
from hiristai_database.models import IntegrationConnection, IntegrationCredential
from hirest_integrations.contracts import IntegrationAuthError

from src.modules.integrations.application import integration_service
from src.modules.resumes.application.resume_service import _lock_active_export_owner
from src.modules.user.erasure import (
    claim_erasure,
    erasure_health,
    prune_expired_erasure_metadata,
    record_erasure_progress,
    remove_connected_services,
)


def test_erasure_progress_is_fenced_and_requires_all_steps(client):
    sessions = client.app.state.sessions
    now = datetime.now(UTC)
    with sessions.begin() as db:
        candidate = Profile(clerk_id="user_erasure_progress", deleted=True)
        other = Profile(clerk_id="user_erasure_neighbor", deleted=False)
        db.add_all([candidate, other])
        db.flush()
        profile_id, other_id = candidate.id, other.id
        db.add(AccountErasureRequest(profile_id=profile_id, requested_at=now - timedelta(days=2)))

    with sessions.begin() as db:
        assert claim_erasure(db, other_id, now) is None
        first = claim_erasure(db, profile_id, now)
        assert first is not None
        assert claim_erasure(db, profile_id, now) is None
        assert record_erasure_progress(db, first, now, step="private_files")
        assert record_erasure_progress(db, first, now, failure="provider_unconfirmed")
        assert claim_erasure(db, profile_id, now) is None
        health = erasure_health(db, now)
        assert health["overdue"] >= 1
        assert health["failed"] >= 1

    retry_time = now + timedelta(minutes=3)
    with sessions.begin() as db:
        retry = claim_erasure(db, profile_id, retry_time)
        assert retry is not None
        assert retry.completed_steps == {"private_files"}
        assert not record_erasure_progress(db, first, retry_time, step="credentials")
        assert record_erasure_progress(db, retry, retry_time, step="credentials")
        assert record_erasure_progress(db, retry, retry_time, step="candidate_data")
        request = db.get(AccountErasureRequest, profile_id)
        assert request.completed_at is None
        assert record_erasure_progress(db, retry, retry_time, step="restore_ledger")
        assert request.completed_at == retry_time
        assert claim_erasure(db, profile_id, retry_time) is None
        assert db.get(Profile, other_id).deleted is False


def test_health_uses_receipt_and_completion_retention_boundaries(client):
    now = datetime.now(UTC)
    with client.app.state.sessions.begin() as db:
        baseline = erasure_health(db, now)
        owner = Profile(clerk_id="user_erasure_expired_audit", deleted=True)
        db.add(owner)
        db.flush()
        db.add(AccountErasureRequest(
            profile_id=owner.id,
            requested_at=now - timedelta(days=92),
            completed_at=now - timedelta(days=90),
        ))
        for age in (29, 30):
            db.add(ClerkWebhookReceipt(
                delivery_id=f"msg_erasure_retention_{age}",
                event_type="user.deleted",
                clerk_id=owner.clerk_id,
                event_timestamp=1,
                outcome="applied",
                processed_at=now - timedelta(days=age),
            ))
        db.flush()
        result = erasure_health(db, now)
        assert result["expired_receipts"] == baseline["expired_receipts"] + 1
        assert result["expired_completed_requests"] == baseline["expired_completed_requests"] + 1
        removed = prune_expired_erasure_metadata(db, now)
        assert removed == {
            "receipts": result["expired_receipts"],
            "completed_requests": result["expired_completed_requests"],
        }
        assert db.get(ClerkWebhookReceipt, "msg_erasure_retention_29") is not None
        assert db.get(AccountErasureRequest, owner.id) is None
        assert db.get(Profile, owner.id).deleted is True


def test_erasure_blocks_new_artifact_writes_but_preserves_other_owners(client):
    with client.app.state.sessions.begin() as db:
        deleted = Profile(clerk_id="user_erasure_export_deleted", deleted=True)
        active = Profile(clerk_id="user_erasure_export_active", deleted=False)
        db.add_all([deleted, active])
        db.flush()
        with pytest.raises(HTTPException) as rejected:
            _lock_active_export_owner(db, deleted.id)
        assert rejected.value.status_code == 403
        _lock_active_export_owner(db, active.id)


def test_credentials_are_retained_until_revocation_is_confirmed(client, monkeypatch):
    now = datetime.now(UTC)
    sessions = client.app.state.sessions
    with sessions.begin() as db:
        owner = Profile(clerk_id="user_erasure_credentials", deleted=True)
        db.add(owner)
        db.flush()
        conn = IntegrationConnection(
            profile_id=owner.id, provider="google_gmail", external_account_id="synthetic",
            account_email="fixture@example.test",
        )
        db.add(conn)
        db.flush()
        db.add(IntegrationCredential(connection_id=conn.id, encrypted_access_token="synthetic"))
        db.add(AccountErasureRequest(profile_id=owner.id))
        db.flush()
        claim = claim_erasure(db, owner.id, now)
        assert claim is not None
        connection_id = conn.id

    monkeypatch.setattr(integration_service, "_get_adapter", lambda _: object())
    with pytest.raises(IntegrationAuthError), sessions.begin() as db:
        remove_connected_services(db, claim, now)
    with sessions.begin() as db:
        assert db.get(IntegrationConnection, connection_id) is not None

    revoked = []
    monkeypatch.setattr(integration_service, "TokenCipher", lambda: SimpleNamespace(decrypt=lambda token: token))
    monkeypatch.setattr(
        integration_service, "_get_adapter",
        lambda _: SimpleNamespace(revoke_token_checked=lambda *, token: revoked.append(token)),
    )
    with sessions.begin() as db:
        assert remove_connected_services(db, claim, now)
        assert db.get(IntegrationConnection, connection_id) is None
    assert revoked == ["synthetic"]
