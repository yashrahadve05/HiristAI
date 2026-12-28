"""Operator-only Clerk identity reconciliation."""

import argparse
import json
import os
from collections import Counter
from datetime import UTC, datetime

import httpx
from dotenv import load_dotenv
from hiristai_database.config import database_url, required
from hiristai_database.engine import application_engine, make_sessions
from hiristai_database.models import Profile
from hiristai_database.repositories import lock_profile
from sqlalchemy import select, text
from sqlalchemy.exc import SQLAlchemyError

from .schemas import ClerkUserData
from .service import identity_values


def read_pages(client, max_pages, size=100):
    cursor = None
    for _ in range(max_pages):
        params = {"limit": size, "order_by": "created_at"}
        if cursor is not None:
            params["starting_after"] = cursor
        fetched_after = datetime.now(UTC)
        response = client.get("https://api.clerk.com/v1/users", params=params)
        response.raise_for_status()
        raw = response.json()
        if not isinstance(raw, list) or len(raw) > size:
            raise ValueError("Unexpected Clerk list response.")
        page = [ClerkUserData.model_validate(user) for user in raw]
        if page and page[-1].id == cursor:
            raise ValueError("Clerk pagination did not advance.")
        yield fetched_after, page
        if len(page) < size:
            return
        cursor = page[-1].id


def merge_snapshot(db, data, fetched_after, *, apply=False):
    profile = db.scalar(select(Profile).where(Profile.clerk_id == data.id))
    if data.deleted or (profile is not None and profile.deleted):
        return "disabled"
    if data.updated_at is None or (
        data.primary_email_address_id is not None
        and not any(e.id == data.primary_email_address_id for e in data.email_addresses)
    ):
        return "incomplete"
    existed = profile is not None
    if apply:
        profile = lock_profile(db, data.id)
    values = identity_values(data)
    if profile is not None:
        if profile.deleted:
            return "disabled"
        if data.updated_at < profile.event_time or (
            profile.last_synced_at is not None
            and profile.last_synced_at >= fetched_after
        ):
            return "stale"
        if (
            existed
            and profile.clerk_updated_at == data.updated_at
            and all(getattr(profile, key) == value for key, value in values.items())
        ):
            return "unchanged"
    if apply:
        for key, value in values.items():
            setattr(profile, key, value)
        if profile.clerk_updated_at != data.updated_at:
            profile.clerk_event_timestamp = None
        profile.clerk_updated_at = data.updated_at
        profile.event_time = data.updated_at
        profile.event_id = "reconciliation"
        profile.last_synced_at = datetime.now(UTC)
    return "updated" if existed else "created"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--max-pages", type=int, default=10, choices=range(1, 101), metavar="1..100"
    )
    parser.add_argument(
        "--apply-to",
        metavar="HOST/DATABASE",
        help="Write only to this exact database target.",
    )
    args = parser.parse_args()
    counts = Counter()
    try:
        load_dotenv()
        url = database_url(os.environ)
        target = f"{url.host}/{url.database}"
        print(f"PostgreSQL target: {target}", flush=True)
        if args.apply_to is not None and args.apply_to != target:
            parser.error(
                "--apply-to must match the configured PostgreSQL host/database."
            )
        key = required(os.environ, "CLERK_SECRET_KEY")
        engine = application_engine(url)
        try:
            sessions = make_sessions(engine)
            with httpx.Client(
                headers={"Authorization": f"Bearer {key}"},
                timeout=10,
                follow_redirects=False,
                trust_env=False,
            ) as client:
                for fetched_after, page in read_pages(client, args.max_pages):
                    with sessions.begin() as db:
                        if args.apply_to is None:
                            db.execute(text("SET TRANSACTION READ ONLY"))
                        page_counts = Counter(
                            merge_snapshot(
                                db, user, fetched_after, apply=args.apply_to is not None
                            )
                            for user in sorted(page, key=lambda user: user.id)
                        )
                    counts.update(page_counts)
        finally:
            engine.dispose()
    except (httpx.HTTPError, SQLAlchemyError, ValueError, RuntimeError) as exc:
        status = (
            exc.response.status_code if isinstance(exc, httpx.HTTPStatusError) else None
        )
        parser.exit(
            1,
            f"Reconciliation stopped ({type(exc).__name__}, HTTP status {status}). "
            f"Completed batches: {json.dumps(dict(counts))}\n",
        )
    print(
        json.dumps(
            {
                "mode": "apply" if args.apply_to else "dry-run",
                "counts": dict(counts),
                "page_limit": args.max_pages,
            }
        )
    )


if __name__ == "__main__":
    main()
