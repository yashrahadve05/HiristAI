import pytest
from hiristai_database.models import ClerkWebhookOutcome, ClerkWebhookReceipt
from sqlalchemy import create_engine, insert, select
from sqlalchemy.exc import IntegrityError


@pytest.fixture
def receipt_engine():
    engine = create_engine("sqlite://")
    ClerkWebhookReceipt.__table__.create(engine)
    try:
        yield engine
    finally:
        engine.dispose()


def receipt(**changes):
    return {
        "delivery_id": "msg_fixture",
        "event_type": "user.created",
        "clerk_id": "user_fixture",
        "event_timestamp": 1_700_000_000_123,
        "object_updated_at": 1_700_000_000_120,
        "outcome": ClerkWebhookOutcome.APPLIED,
    } | changes


def test_delivery_receipt_is_unique_and_keeps_provider_and_processing_time(
    receipt_engine,
):
    table = ClerkWebhookReceipt.__table__
    with receipt_engine.begin() as connection:
        connection.execute(insert(table).values(**receipt()))
    with pytest.raises(IntegrityError), receipt_engine.begin() as connection:
        connection.execute(insert(table).values(**receipt(outcome="ignored_stale")))
    with receipt_engine.connect() as connection:
        rows = connection.execute(select(table)).mappings().all()
    assert len(rows) == 1
    assert rows[0]["outcome"] == ClerkWebhookOutcome.APPLIED
    assert rows[0]["event_timestamp"] == 1_700_000_000_123
    assert rows[0]["object_updated_at"] == 1_700_000_000_120
    assert rows[0]["processed_at"] is not None
    assert rows[0]["diagnostic_code"] is None


@pytest.mark.parametrize("outcome", list(ClerkWebhookOutcome))
def test_supported_terminal_outcomes_can_be_recorded(receipt_engine, outcome):
    with receipt_engine.begin() as connection:
        connection.execute(
            insert(ClerkWebhookReceipt).values(**receipt(outcome=outcome))
        )


@pytest.mark.parametrize(
    "changes",
    [
        {"event_type": "session.created"},
        {"outcome": "processing"},
        {"event_timestamp": -1},
        {"object_updated_at": -1},
        {"identity_hash": "not-a-sha256-digest"},
    ],
)
def test_invalid_receipt_metadata_rolls_back(receipt_engine, changes):
    with pytest.raises(IntegrityError), receipt_engine.begin() as connection:
        connection.execute(insert(ClerkWebhookReceipt).values(**receipt(**changes)))
    with receipt_engine.connect() as connection:
        assert (
            connection.execute(select(ClerkWebhookReceipt.delivery_id)).first() is None
        )
