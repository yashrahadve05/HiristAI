import pytest
from pydantic import ValidationError
from src.modules.user.schemas import ClerkUserEvent


@pytest.mark.parametrize("event_type", ["user.created", "user.updated"])
def test_identity_fields_and_email_verification_are_typed(event_type):
    event = ClerkUserEvent.model_validate(
        {
            "type": event_type,
            "timestamp": 1_700_000_000_123,
            "instance_id": "ins_fixture",
            "data": {
                "id": "user_fixture",
                "first_name": "José",
                "last_name": "শর্মা",
                "created_at": 1_600_000_000_001,
                "updated_at": 1_700_000_000_120,
                "primary_email_address_id": "idn_primary",
                "email_addresses": [
                    {
                        "id": "idn_other",
                        "email_address": "other@example.com",
                        "verification": {"status": "unverified"},
                    },
                    {
                        "id": "idn_primary",
                        "email_address": "primary@example.com",
                        "verification": {
                            "status": "verified",
                            "strategy": "email_code",
                        },
                    },
                ],
                "private_metadata": {"provider_only": "ignored"},
            },
        }
    )
    assert event.data.first_name == "José"
    assert event.data.last_name == "শর্মা"
    assert event.data.created_at == 1_600_000_000_001
    assert event.data.updated_at == 1_700_000_000_120
    assert event.timestamp == 1_700_000_000_123
    addresses = {address.id: address for address in event.data.email_addresses}
    primary = addresses[event.data.primary_email_address_id]
    assert primary.email_address == "primary@example.com"
    assert primary.verification.status == "verified"
    assert addresses["idn_other"].verification.status == "unverified"
    assert "private_metadata" not in event.data.model_dump()
    assert "strategy" not in primary.verification.model_dump()


def test_existing_email_only_payload_and_missing_verification_remain_valid():
    event = ClerkUserEvent.model_validate(
        {
            "type": "user.updated",
            "timestamp": 10,
            "data": {
                "id": "user_existing",
                "primary_email_address_id": "idn_existing",
                "email_addresses": [
                    {"id": "idn_existing", "email_address": "old@example.com"}
                ],
            },
        }
    )
    assert event.data.first_name is None
    assert event.data.last_name is None
    assert event.data.created_at is None
    assert event.data.updated_at is None
    assert event.data.email_addresses[0].verification is None


def test_nullable_names_and_verification_can_be_cleared():
    event = ClerkUserEvent.model_validate(
        {
            "type": "user.updated",
            "timestamp": 11,
            "data": {
                "id": "user_fixture",
                "first_name": None,
                "last_name": None,
                "primary_email_address_id": None,
                "email_addresses": [
                    {
                        "id": "idn_fixture",
                        "email_address": "candidate@example.com",
                        "verification": None,
                    }
                ],
            },
        }
    )
    assert {"first_name", "last_name"} <= event.data.model_fields_set
    assert event.data.first_name is None
    assert event.data.primary_email_address_id is None
    assert event.data.email_addresses[0].verification is None


def test_minimal_deleted_user_payload_is_valid():
    event = ClerkUserEvent.model_validate(
        {
            "object": "event",
            "type": "user.deleted",
            "timestamp": 12,
            "data": {"object": "user", "id": "user_deleted", "deleted": True},
        }
    )
    assert event.data.deleted is True
    assert event.data.updated_at is None
    assert event.data.email_addresses == []


@pytest.mark.parametrize("field", ["timestamp", "created_at", "updated_at"])
@pytest.mark.parametrize("value", [-1, 9_223_372_036_854_775_808])
def test_timestamps_fit_nonnegative_postgresql_bigint(field, value):
    payload = {"type": "user.created", "timestamp": 10, "data": {"id": "user_fixture"}}
    target = payload if field == "timestamp" else payload["data"]
    target[field] = value
    with pytest.raises(ValidationError):
        ClerkUserEvent.model_validate(payload)


@pytest.mark.parametrize(
    "change",
    [
        {"type": "session.created"},
        {"data": {"id": "service:fixture"}},
        {"timestamp": None},
    ],
)
def test_invalid_lifecycle_envelopes_are_rejected(change):
    payload = {"type": "user.created", "timestamp": 10, "data": {"id": "user_fixture"}}
    with pytest.raises(ValidationError):
        ClerkUserEvent.model_validate(payload | change)
