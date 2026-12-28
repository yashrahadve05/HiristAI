from uuid import uuid4

import pytest
from alembic import command
from hiristai_database.migration import expected_revisions, migration_config
from hiristai_database.models import ClerkWebhookReceipt
from sqlalchemy import create_engine, inspect, make_url, text
from sqlalchemy.exc import DataError, IntegrityError

IDENTITY_COLUMNS = (
    "first_name",
    "last_name",
    "email_verified",
    "clerk_created_at",
    "clerk_updated_at",
    "clerk_event_timestamp",
    "last_synced_at",
)


@pytest.fixture
def migration_database(database):
    # A search_path including public can reuse its alembic_version and silently
    # skip migrations. Use a separate database in the disposable test cluster.
    url = make_url(database).set(drivername="postgresql+psycopg")
    name = "migration_" + uuid4().hex
    admin = create_engine(url, isolation_level="AUTOCOMMIT", hide_parameters=True)
    try:
        with admin.connect() as connection:
            connection.execute(text(f"CREATE DATABASE {name}"))
        yield url.set(database=name)
    finally:
        with admin.connect() as connection:
            connection.execute(text(f"DROP DATABASE IF EXISTS {name}"))
        admin.dispose()


def test_packaged_history_preserves_existing_revision(migration_database):
    url = migration_database
    config = migration_config()
    config.attributes["url"] = url
    engine = create_engine(url)
    identity = uuid4()
    upload_id = uuid4()
    try:
        command.upgrade(config, "0001_profiles")
        with engine.begin() as connection:
            assert not set(IDENTITY_COLUMNS) & {
                column["name"]
                for column in inspect(connection).get_columns("candidate_profiles")
            }
            connection.execute(text("CREATE TABLE external_table (id int PRIMARY KEY)"))
            connection.execute(
                text("""
                    INSERT INTO candidate_profiles (id, clerk_id, event_time, event_id, deleted)
                    VALUES (:id, 'user_migration', 0, '', false)
                """),
                {"id": identity},
            )
            connection.execute(
                text("""
                    INSERT INTO candidate_uploads (id, profile_id, filename, digest)
                    VALUES (:upload, :owner, 'old.pdf', 'digest')
                """),
                {"upload": upload_id, "owner": identity},
            )
            connection.execute(
                text(
                    "UPDATE candidate_profiles SET resume_id = :upload WHERE id = :owner"
                ),
                {"upload": upload_id, "owner": identity},
            )
            connection.execute(
                text("""
                    UPDATE candidate_profiles
                    SET email = 'candidate@example.com',
                        preferences = '{"target_roles":["Engineer"]}'::jsonb,
                        completed_at = now(),
                        event_time = 1700000000123,
                        event_id = 'msg_legacy'
                    WHERE id = :owner
                """),
                {"owner": identity},
            )
            legacy_profile = dict(
                connection.execute(
                    text("SELECT * FROM candidate_profiles WHERE id = :owner"),
                    {"owner": identity},
                )
                .mappings()
                .one()
            )
        command.upgrade(config, "head")
        command.check(config)
        with engine.connect() as connection:
            assert set(
                connection.scalars(text("SELECT version_num FROM alembic_version"))
            ) == (expected_revisions())
            assert (
                connection.scalar(
                    text(
                        "SELECT id FROM candidate_profiles WHERE clerk_id = 'user_migration'"
                    )
                )
                == identity
            )
            schema = inspect(connection)
            upgraded_profile = (
                connection.execute(
                    text("SELECT * FROM candidate_profiles WHERE id = :owner"),
                    {"owner": identity},
                )
                .mappings()
                .one()
            )
            assert {
                key: upgraded_profile[key] for key in legacy_profile
            } == legacy_profile
            assert all(upgraded_profile[name] is None for name in IDENTITY_COLUMNS)
            assert all(
                column["nullable"] and column["default"] is None
                for column in schema.get_columns("candidate_profiles")
                if column["name"] in IDENTITY_COLUMNS
            )
            assert schema.has_table("clerk_webhook_receipts")
            assert {
                fk["name"] for fk in schema.get_foreign_keys("candidate_profiles")
            } == {"fk_current_resume"}
            assert {
                index["name"] for index in schema.get_indexes("candidate_uploads")
            } == {"ix_candidate_uploads_created_at", "ix_candidate_uploads_profile_id"}
            assert schema.has_table("external_table")
            assert {"write_token", "write_expires_at"} <= {
                column["name"] for column in schema.get_columns("candidate_uploads")
            }
            assert (
                connection.scalar(
                    text("SELECT resume_id FROM candidate_profiles WHERE id = :owner"),
                    {"owner": identity},
                )
                == upload_id
            )
            assert (
                connection.scalar(
                    text("SELECT status FROM resume_parses WHERE upload_id = :id"),
                    {"id": upload_id},
                )
                is None
            )
    finally:
        engine.dispose()


def test_clerk_identity_downgrade_protects_receipts_and_populated_fields(
    migration_database,
):
    url = migration_database
    config = migration_config()
    config.attributes["url"] = url
    engine = create_engine(url, hide_parameters=True)
    identity = uuid4()
    table = ClerkWebhookReceipt.__table__
    receipt = {
        "delivery_id": "msg_migration",
        "clerk_id": "user_migration",
        "event_type": "user.created",
        "event_timestamp": 1_700_000_000_123,
        "outcome": "applied",
    }
    try:
        command.upgrade(config, "head")
        with engine.begin() as connection:
            # The preceding application's INSERT remains valid after upgrade.
            connection.execute(
                text("""
                    INSERT INTO candidate_profiles (id, clerk_id, event_time, event_id, deleted)
                    VALUES (:id, 'user_migration', 0, '', false)
                """),
                {"id": identity},
            )
            connection.execute(table.insert().values(**receipt))
        with pytest.raises(IntegrityError), engine.begin() as connection:
            connection.execute(table.insert().values(**receipt))
        with pytest.raises(DataError), engine.begin() as connection:
            connection.execute(
                table.insert().values(
                    **(
                        receipt
                        | {"delivery_id": "msg_long_code", "diagnostic_code": "x" * 65}
                    )
                )
            )
        with pytest.raises(RuntimeError, match="Retain Clerk identity data"):
            command.downgrade(config, "0021_remote_feed_india")
        with engine.begin() as connection:
            assert (
                connection.execute(table.select()).mappings().one()["delivery_id"]
                == "msg_migration"
            )
            connection.execute(
                table.delete().where(table.c.delivery_id == "msg_migration")
            )
            connection.execute(
                text(
                    "UPDATE candidate_profiles SET email_verified = false WHERE id = :id"
                ),
                {"id": identity},
            )
        with pytest.raises(RuntimeError, match="Retain Clerk identity data"):
            command.downgrade(config, "0021_remote_feed_india")
        with engine.begin() as connection:
            connection.execute(
                text(
                    "UPDATE candidate_profiles SET email_verified = NULL WHERE id = :id"
                ),
                {"id": identity},
            )
        command.downgrade(config, "0021_remote_feed_india")
        with engine.connect() as connection:
            assert not inspect(connection).has_table("clerk_webhook_receipts")
            assert not set(IDENTITY_COLUMNS) & {
                column["name"]
                for column in inspect(connection).get_columns("candidate_profiles")
            }
            assert (
                connection.scalar(
                    text(
                        "SELECT id FROM candidate_profiles WHERE clerk_id = 'user_migration'"
                    )
                )
                == identity
            )
        command.upgrade(config, "head")
        command.check(config)
    finally:
        engine.dispose()
