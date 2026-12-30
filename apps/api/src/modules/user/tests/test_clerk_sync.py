from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from threading import Barrier
from uuid import uuid4

import pytest
from hiristai_database.models import ClerkWebhookReceipt, Profile, Upload
from sqlalchemy import func, select, text

PATH = "/internal/webhooks/clerk"
PREFERENCES = {
    "target_roles": ["Engineer"],
    "experience": "Fresher / first job",
    "arrangements": ["Remote"],
    "remote_country": "India",
}


@pytest.fixture
def owner():
    return "user_sync_" + uuid4().hex


def delivery_id():
    return "msg_" + uuid4().hex


def event(owner, stamp=20, *, updated_at=20, kind="user.updated", **identity):
    data = {
        "id": owner,
        "first_name": "Jos\u00e9",
        "last_name": "Candidate",
        "created_at": 1,
        "updated_at": updated_at,
        "primary_email_address_id": "idn_primary",
        "email_addresses": [
            {"id": "idn_other", "email_address": "other@example.com"},
            {
                "id": "idn_primary",
                "email_address": "primary@example.com",
                "verification": {"status": "verified"},
            },
        ],
    } | identity
    if updated_at is None:
        data.pop("updated_at")
    return {"type": kind, "timestamp": stamp, "data": data}


def send(client, headers, payload, delivery):
    auth = headers(
        "service:hiristai-api-gateway",
        scope=["webhooks:clerk:deliver"],
        event_id=delivery,
    )
    return client.post(PATH, json=payload, headers=auth | {"x-clerk-svix-id": delivery})


def snapshot(client, owner):
    with client.app.state.sessions.begin() as db:
        profile = db.scalar(select(Profile).where(Profile.clerk_id == owner))
        return (
            {
                column.name: getattr(profile, column.name)
                for column in Profile.__table__.columns
            }
            if profile is not None
            else None
        )


def receipts(client, owner):
    with client.app.state.sessions.begin() as db:
        return list(
            db.scalars(
                select(ClerkWebhookReceipt).where(ClerkWebhookReceipt.clerk_id == owner)
            )
        )


def test_delayed_creation_preserves_onboarding_and_resume(client, headers, owner):
    assert client.post("/profile", json=PREFERENCES, headers=headers(owner)).is_success
    before = snapshot(client, owner)
    upload_id = uuid4()
    completed = datetime.now(UTC)
    with client.app.state.sessions.begin() as db:
        db.add(
            Upload(
                id=upload_id,
                profile_id=before["id"],
                filename="resume.pdf",
                digest="fixture",
            )
        )
        db.flush()
        profile = db.get(Profile, before["id"])
        profile.resume_id = upload_id
        profile.completed_at = completed
    payload = event(owner, kind="user.created")
    payload["data"]["private_metadata"] = {"not_for_storage": "fixture"}
    key = delivery_id()
    response = send(client, headers, payload, key)
    assert response.status_code == 200
    assert response.json() == {"received": True}
    after = snapshot(client, owner)
    assert after["id"] == before["id"]
    assert after["preferences"] == before["preferences"]
    assert after["resume_id"] == upload_id
    assert after["completed_at"] == completed
    assert (
        after["first_name"],
        after["last_name"],
        after["email"],
        after["email_verified"],
    ) == ("Jos\u00e9", "Candidate", "primary@example.com", True)
    assert (
        after["clerk_created_at"],
        after["clerk_updated_at"],
        after["clerk_event_timestamp"],
    ) == (1, 20, 20)
    assert after["last_synced_at"] is not None
    recorded = receipts(client, owner)
    assert len(recorded) == 1
    assert recorded[0].delivery_id == key
    assert recorded[0].outcome == "applied"
    assert len(recorded[0].identity_hash) == 64
    assert recorded[0].diagnostic_code is None


def test_primary_email_and_unknown_verification_and_nullable_names(
    client, headers, owner
):
    assert send(client, headers, event(owner), delivery_id()).is_success
    # Older minimal contracts omit names; these must not erase an existing name.
    payload = {
        "type": "user.updated",
        "timestamp": 30,
        "data": {
            "id": owner,
            "updated_at": 30,
            "primary_email_address_id": "idn_new",
            "email_addresses": [
                {
                    "id": "idn_new",
                    "email_address": "new@example.com",
                    "verification": {"status": "unverified"},
                }
            ],
        },
    }
    assert send(client, headers, payload, delivery_id()).is_success
    changed = snapshot(client, owner)
    assert changed["email"] == "new@example.com"
    assert changed["email_verified"] is False
    assert changed["first_name"] == "Jos\u00e9"
    assert changed["clerk_created_at"] == 1
    payload["timestamp"] = payload["data"]["updated_at"] = 40
    payload["data"]["email_addresses"][0].pop("verification")
    assert send(client, headers, payload, delivery_id()).is_success
    assert snapshot(client, owner)["email_verified"] is None
    cleared = event(
        owner,
        50,
        updated_at=50,
        first_name=None,
        last_name=None,
        primary_email_address_id=None,
        email_addresses=[],
    )
    assert send(client, headers, cleared, delivery_id()).is_success
    row = snapshot(client, owner)
    assert all(
        row[field] is None
        for field in ("first_name", "last_name", "email", "email_verified")
    )


@pytest.mark.parametrize(
    "initial_object,initial_event,next_object,next_event,changed,expected",
    [
        (20, 20, 10, 100, True, "ignored_stale"),
        (20, 20, 20, 10, True, "ignored_stale"),
        (20, 10, 20, 20, True, "applied"),
        (20, 100, 30, 10, True, "applied"),
        (20, 20, 20, 20, False, "ignored_unchanged"),
        (20, 20, 20, 20, True, "needs_reconciliation"),
        (None, 20, None, 10, True, "ignored_stale"),
        (None, 20, None, 30, True, "applied"),
    ],
)
def test_provider_versions_control_ordering(
    client,
    headers,
    owner,
    initial_object,
    initial_event,
    next_object,
    next_event,
    changed,
    expected,
):
    assert send(
        client,
        headers,
        event(owner, initial_event, updated_at=initial_object),
        delivery_id(),
    ).is_success
    before = snapshot(client, owner)
    incoming = event(
        owner,
        next_event,
        updated_at=next_object,
        first_name="Changed" if changed else "Jos\u00e9",
    )
    key = delivery_id()
    assert send(client, headers, incoming, key).is_success
    after = snapshot(client, owner)
    result = next(r for r in receipts(client, owner) if r.delivery_id == key)
    assert result.outcome == expected
    if expected == "applied":
        assert after["first_name"] == "Changed"
        assert after["clerk_updated_at"] == next_object
        assert after["clerk_event_timestamp"] == next_event
    else:
        assert after == before
    assert result.diagnostic_code == (
        "IDENTITY_VERSION_CONFLICT" if expected == "needs_reconciliation" else None
    )


def test_exact_replay_after_newer_event_does_not_change_profile_or_receipt(
    client, headers, owner
):
    original, key = event(owner, kind="user.created"), delivery_id()
    assert send(client, headers, original, key).is_success
    original_receipt = receipts(client, owner)[0]
    assert send(
        client,
        headers,
        event(owner, 30, updated_at=30, first_name="Latest"),
        delivery_id(),
    ).is_success
    before = snapshot(client, owner)
    assert send(client, headers, original, key).is_success
    assert snapshot(client, owner) == before
    rows = receipts(client, owner)
    assert len(rows) == 2
    assert (
        next(r for r in rows if r.delivery_id == key).processed_at
        == original_receipt.processed_at
    )


def test_receipt_replay_does_not_reprovision_a_removed_profile(client, headers, owner):
    payload, key = event(owner), delivery_id()
    assert send(client, headers, payload, key).is_success
    with client.app.state.sessions.begin() as db:
        profile = db.scalar(select(Profile).where(Profile.clerk_id == owner))
        db.delete(profile)
    assert send(client, headers, payload, key).is_success
    assert snapshot(client, owner) is None
    assert len(receipts(client, owner)) == 1


@pytest.mark.parametrize("change", ["identity", "timestamp", "type", "subject"])
def test_reused_delivery_rejects_different_event_without_partial_writes(
    client, headers, owner, change
):
    original, key = event(owner), delivery_id()
    assert send(client, headers, original, key).is_success
    before = snapshot(client, owner)
    modified = event(owner)
    if change == "identity":
        modified["data"]["first_name"] = "Changed"
    elif change == "timestamp":
        modified["timestamp"] = 30
    elif change == "type":
        modified["type"] = "user.created"
    else:
        modified["data"]["id"] = owner + "_other"
    response = send(client, headers, modified, key)
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "PROFILE_CONFLICT"
    assert snapshot(client, owner) == before
    assert snapshot(client, owner + "_other") is None
    assert len(receipts(client, owner)) == 1


def test_incomplete_primary_email_is_flagged_without_erasing_identity(
    client, headers, owner
):
    assert send(client, headers, event(owner), delivery_id()).is_success
    before = snapshot(client, owner)
    key = delivery_id()
    assert send(
        client,
        headers,
        event(owner, 30, updated_at=30, primary_email_address_id="idn_missing"),
        key,
    ).is_success
    assert snapshot(client, owner) == before
    row = next(r for r in receipts(client, owner) if r.delivery_id == key)
    assert row.outcome == "needs_reconciliation"
    assert row.diagnostic_code == "PRIMARY_EMAIL_MISSING"


@pytest.mark.parametrize("ambiguous_event_time", [10, 50, 100])
def test_legacy_clock_is_preserved_until_a_newer_snapshot(
    client, headers, owner, ambiguous_event_time
):
    with client.app.state.sessions.begin() as db:
        db.add(
            Profile(
                clerk_id=owner,
                email="legacy@example.com",
                event_time=50,
                event_id="1:legacy",
            )
        )
    before = snapshot(client, owner)
    assert send(
        client, headers, event(owner, 100, updated_at=49), delivery_id()
    ).is_success
    assert snapshot(client, owner) == before
    assert send(
        client,
        headers,
        event(owner, ambiguous_event_time, updated_at=50),
        delivery_id(),
    ).is_success
    assert snapshot(client, owner) == before
    assert send(
        client, headers, event(owner, 51, updated_at=51), delivery_id()
    ).is_success
    assert snapshot(client, owner)["id"] == before["id"]
    assert snapshot(client, owner)["clerk_updated_at"] == 51
    assert {r.outcome for r in receipts(client, owner)} == {
        "ignored_stale",
        "needs_reconciliation",
        "applied",
    }


@pytest.mark.parametrize("existing", [False, True])
def test_commit_failure_rolls_back_identity_and_receipt_then_allows_retry(
    client, headers, owner, existing
):
    if existing:
        assert send(client, headers, event(owner), delivery_id()).is_success
    before = snapshot(client, owner)
    key = delivery_id()
    payload = event(owner, 30, updated_at=30, first_name="Retried")
    suffix = uuid4().hex
    engine = client.app.state.sessions.kw["bind"]
    with engine.begin() as connection:
        connection.execute(
            text(f"""CREATE FUNCTION fail_sync_{suffix}() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN RAISE EXCEPTION 'fixture failure with private database detail'; END $$""")
        )
        # Fail at COMMIT, after both projection and receipt writes have executed.
        connection.execute(
            text(f"""CREATE CONSTRAINT TRIGGER fail_sync_{suffix}
            AFTER INSERT ON clerk_webhook_receipts DEFERRABLE INITIALLY DEFERRED
            FOR EACH ROW WHEN (NEW.delivery_id = '{key}')
            EXECUTE FUNCTION fail_sync_{suffix}()""")
        )
    try:
        response = send(client, headers, payload, key)
        assert response.status_code == 503
        assert response.json()["error"]["code"] == "SERVICE_UNAVAILABLE"
        assert "private database detail" not in response.text
        assert snapshot(client, owner) == before
        assert not any(r.delivery_id == key for r in receipts(client, owner))
    finally:
        with engine.begin() as connection:
            connection.execute(
                text(f"DROP TRIGGER fail_sync_{suffix} ON clerk_webhook_receipts")
            )
            connection.execute(text(f"DROP FUNCTION fail_sync_{suffix}()"))
    assert send(client, headers, payload, key).is_success
    assert snapshot(client, owner)["first_name"] == "Retried"
    assert sum(r.delivery_id == key for r in receipts(client, owner)) == 1


def test_onboarding_and_webhook_provisioning_can_race(client, headers, owner):
    barrier = Barrier(2)

    def save_preferences():
        barrier.wait(timeout=5)
        return client.post("/profile", json=PREFERENCES, headers=headers(owner))

    def deliver():
        barrier.wait(timeout=5)
        return send(client, headers, event(owner, kind="user.created"), delivery_id())

    with ThreadPoolExecutor(max_workers=2) as workers:
        pending = [workers.submit(save_preferences), workers.submit(deliver)]
        assert all(future.result(timeout=15).is_success for future in pending)
    row = snapshot(client, owner)
    assert row["email"] == "primary@example.com"
    assert row["preferences"]["target_roles"] == PREFERENCES["target_roles"]
    with client.app.state.sessions.begin() as db:
        assert (
            db.scalar(
                select(func.count())
                .select_from(Profile)
                .where(Profile.clerk_id == owner)
            )
            == 1
        )


def test_concurrent_retries_create_one_profile_and_receipt(client, headers, owner):
    payload, key = event(owner), delivery_id()
    with ThreadPoolExecutor(max_workers=6) as workers:
        pending = [
            workers.submit(send, client, headers, payload, key) for _ in range(6)
        ]
        assert all(future.result(timeout=15).status_code == 200 for future in pending)
    assert len(receipts(client, owner)) == 1
    with client.app.state.sessions.begin() as db:
        assert (
            db.scalar(
                select(func.count())
                .select_from(Profile)
                .where(Profile.clerk_id == owner)
            )
            == 1
        )


def test_concurrent_out_of_order_events_converge_on_latest_version(
    client, headers, owner
):
    with ThreadPoolExecutor(max_workers=6) as workers:
        pending = [
            workers.submit(
                send,
                client,
                headers,
                event(owner, stamp, updated_at=stamp, first_name=str(stamp)),
                delivery_id(),
            )
            for stamp in (30, 10, 60, 20, 50, 40)
        ]
        assert all(future.result(timeout=15).status_code == 200 for future in pending)
    assert snapshot(client, owner)["first_name"] == "60"
    assert len(receipts(client, owner)) == 6


def test_concurrent_cross_subject_delivery_collision_rolls_back_loser(
    client, headers, owner
):
    barrier, key = Barrier(2), delivery_id()
    owners = (owner, owner + "_other")

    def deliver(subject):
        barrier.wait(timeout=5)
        return send(client, headers, event(subject), key)

    with ThreadPoolExecutor(max_workers=2) as workers:
        pending = [workers.submit(deliver, subject) for subject in owners]
        assert sorted(f.result(timeout=15).status_code for f in pending) == [200, 409]
    assert sum(snapshot(client, subject) is not None for subject in owners) == 1
    assert sum(len(receipts(client, subject)) for subject in owners) == 1


def test_deletion_receipt_and_tombstone_retain_candidate_data(
    client, headers, owner
):
    assert send(client, headers, event(owner), delivery_id()).is_success
    assert client.post("/profile", json=PREFERENCES, headers=headers(owner)).is_success
    active = snapshot(client, owner)
    with client.app.state.sessions.begin() as db:
        upload = Upload(id=uuid4(), profile_id=active["id"], filename="resume.pdf", digest="fixture")
        db.add(upload)
        db.flush()
        profile = db.get(Profile, active["id"])
        profile.resume_id = upload.id
        profile.completed_at = datetime.now(UTC)
    active = snapshot(client, owner)
    key = delivery_id()
    deleted = {
        "type": "user.deleted",
        "timestamp": 30,
        "data": {"id": owner, "deleted": True},
    }
    assert send(client, headers, deleted, key).is_success
    before = snapshot(client, owner)
    assert before["deleted"] is True
    assert before["email"] == "primary@example.com"
    for field in ("id", "preferences", "resume_id", "completed_at", "first_name"):
        assert before[field] == active[field]
    assert send(client, headers, deleted, key).is_success
    assert send(
        client, headers, event(owner, 100, updated_at=100), delivery_id()
    ).is_success
    assert snapshot(client, owner) == before
    assert {r.outcome for r in receipts(client, owner)} == {
        "applied",
        "ignored_deleted",
    }
    assert client.get("/profile", headers=headers(owner)).status_code == 403

    from hiristai_database.models import AccountErasureRequest

    with client.app.state.sessions.begin() as db:
        assert db.get(AccountErasureRequest, active["id"]) is not None


@pytest.mark.parametrize(
    "case,status",
    [
        ("anonymous", 401),
        ("expired", 401),
        ("candidate", 403),
        ("wrong_scope", 403),
        ("wrong_subject", 403),
        ("mismatched_delivery", 403),
        ("missing_delivery", 403),
        ("long_delivery", 403),
    ],
)
def test_receiver_requires_verified_service_identity_before_writes(
    client, headers, owner, case, status
):
    key = delivery_id()
    token = {"scope": ["webhooks:clerk:deliver"], "event_id": key}
    subject = "service:hiristai-api-gateway"
    if case == "expired":
        token["exp"] = 1
    elif case == "candidate":
        subject, token = owner, {}
    elif case == "wrong_scope":
        token["scope"] = ["webhooks:clerk:deliver", "user:request"]
    elif case == "wrong_subject":
        subject = "service:other"
    elif case == "mismatched_delivery":
        token["event_id"] = "msg_other"
    elif case == "long_delivery":
        key = token["event_id"] = "x" * 256
    auth = {} if case == "anonymous" else headers(subject, **token)
    if case != "missing_delivery":
        auth["x-clerk-svix-id"] = key
    response = client.post(PATH, json=event(owner), headers=auth)
    assert response.status_code == status
    assert snapshot(client, owner) is None
    assert receipts(client, owner) == []
