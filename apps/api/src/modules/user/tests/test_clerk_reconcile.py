from datetime import UTC, datetime

import httpx
from hiristai_database.models import Profile
from sqlalchemy import select, text
from src.modules.user.reconcile_clerk import merge_snapshot, read_pages
from src.modules.user.schemas import ClerkUserData


def test_cursor_pagination_uses_last_clerk_id():
    calls = []

    def respond(request):
        calls.append(request.url.params.get("starting_after"))
        return httpx.Response(200, json=[{"id": "user_first"}] if len(calls) == 1 else [])

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        list(read_pages(client, 2, size=1))
    assert calls == [None, "user_first"]


def test_preview_and_apply_keep_tombstones_and_newer_identity(client):
    sessions = client.app.state.sessions
    active = ClerkUserData(id="user_reconcile_new", first_name="Candidate", updated_at=20)
    disabled = active.model_copy(update={"id": "user_reconcile_deleted"})
    with sessions.begin() as db:
        db.add(Profile(clerk_id=disabled.id, deleted=True, first_name="Retained"))
    with sessions.begin() as db:
        db.execute(text("SET TRANSACTION READ ONLY"))
        assert merge_snapshot(db, active, datetime.now(UTC)) == "created"
        assert db.scalar(select(Profile).where(Profile.clerk_id == active.id)) is None
    with sessions.begin() as db:
        assert merge_snapshot(db, active, datetime.now(UTC), apply=True) == "created"
        assert merge_snapshot(db, disabled, datetime.now(UTC), apply=True) == "disabled"
    with sessions.begin() as db:
        old = active.model_copy(update={"updated_at": 19, "first_name": "Old"})
        assert merge_snapshot(db, old, datetime.now(UTC), apply=True) == "stale"
        assert merge_snapshot(db, active, datetime.now(UTC), apply=True) == "unchanged"
        row = db.scalar(select(Profile).where(Profile.clerk_id == disabled.id))
        assert row.deleted and row.first_name == "Retained"
