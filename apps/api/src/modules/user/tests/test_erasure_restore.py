import os
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import boto3
import pytest
from alembic import command
from hiristai_database.engine import make_sessions
from hiristai_database.job_models import Company, Job
from hiristai_database.migration import migration_config
from hiristai_database.models import AccountErasureRequest, Profile, ResumeParse, Upload
from hiristai_database.repositories import lock_profile
from moto import mock_aws
from sqlalchemy import create_engine, select, text
from sqlalchemy.exc import IntegrityError

from src.modules.user.erasure import (
    RestoreDeletion,
    claim_erasure,
    read_restore_deletion,
    replay_restore_deletion,
    retain_restore_deletion,
)
from src.modules.user.erasure_cleanup import advance_erasure
from src.modules.user.schemas import ClerkUserEvent
from src.modules.user.service import synchronize_clerk_user
from src.modules.user.tests.test_migrations import migration_database  # noqa: F401


def test_restore_replays_external_ledger_before_reopening(migration_database, tmp_path):
    pg_bin = os.getenv("ERASURE_RESTORE_PGBIN")
    if not pg_bin:
        pytest.skip("Set ERASURE_RESTORE_PGBIN to run pg_dump and pg_restore.")
    url = migration_database
    source = create_engine(url, hide_parameters=True)
    admin = create_engine(url, isolation_level="AUTOCOMMIT", hide_parameters=True)
    restored_name = "erasure_restore_" + uuid4().hex
    restored = None
    restored_created = False
    try:
        config = migration_config()
        config.attributes["url"] = url
        command.upgrade(config, "head")
        with make_sessions(source).begin() as db:
            owner = Profile(clerk_id="user_restore_owner", email="fixture@example.test")
            neighbor = Profile(clerk_id="user_restore_neighbor")
            company = Company(name="Restore Test Company", normalized_name="restore test company")
            db.add_all([owner, neighbor, company])
            db.flush()
            job = Job(
                company_id=company.id, company_name=company.name, title="Engineer",
                normalized_title="engineer", canonical_url="https://example.test/restore-job",
                description_text="Shared catalogue fixture", content_hash="restore", fingerprint="restore",
            )
            upload = Upload(id=uuid4(), profile_id=owner.id, filename="fixture.pdf", digest="fixture")
            db.add_all([upload, job])
            db.flush()
            owner.resume_id = upload.id
            db.add(ResumeParse(upload_id=upload.id, status="parsed", result={"content": "synthetic"}))
            owner_id, neighbor_id, job_id, upload_id, upload_key = (
                owner.id, neighbor.id, job.id, upload.id, upload.key
            )
        shared_env = dict(os.environ, PGPASSWORD=url.password)
        common = ["-h", url.host, "-p", str(url.port), "-U", url.username]
        backup = tmp_path / "pre-deletion.dump"
        subprocess.run(
            [str(Path(pg_bin) / "pg_dump"), *common, "-Fc", "-f", str(backup), url.database],
            env=shared_env, check=True, capture_output=True, timeout=45,
        )
        now = datetime.now(UTC)
        ledger = tmp_path / "independent-ledger"
        ledger.mkdir()
        deletion = RestoreDeletion(owner_id, "user_restore_owner", now)
        record = retain_restore_deletion(ledger, deletion)
        assert retain_restore_deletion(ledger, deletion) == record
        with admin.connect() as db:
            db.execute(text(f"CREATE DATABASE {restored_name}"))
        restored_created = True
        subprocess.run(
            [str(Path(pg_bin) / "pg_restore"), *common, "--exit-on-error", "-d", restored_name, str(backup)],
            env=shared_env, check=True, capture_output=True, timeout=45,
        )
        restored = create_engine(url.set(database=restored_name), hide_parameters=True)
        sessions = make_sessions(restored)
        with sessions.begin() as db:
            assert db.get(Profile, owner_id).deleted is False
            entry = read_restore_deletion(record)
            replay_restore_deletion(db, entry)
            replay_restore_deletion(db, entry)
            assert lock_profile(db, entry.clerk_id).deleted is True
            assert db.get(AccountErasureRequest, owner_id).requested_at == now
            claim = claim_erasure(db, owner_id, now)
            assert claim is not None

        with mock_aws():
            s3 = boto3.client(
                "s3", region_name="us-east-1", endpoint_url="https://s3.amazonaws.com",
                aws_access_key_id="testing", aws_secret_access_key="testing",
                aws_session_token="testing",
            )
            bucket = "disposable-erasure-restore"
            s3.create_bucket(Bucket=bucket)
            s3.put_object(Bucket=bucket, Key=upload_key, Body=b"synthetic")
            neighbor_key = f"profiles/{neighbor_id}/fixture"
            s3.put_object(Bucket=bucket, Key=neighbor_key, Body=b"untouched")
            folder = tmp_path / str(owner_id)
            folder.mkdir()
            (folder / "fixture.pdf").write_bytes(b"synthetic")
            for expected in ("pending", "pending", "pending", "completed"):
                with sessions.begin() as db:
                    assert advance_erasure(
                        db, claim, now, ledger_directory=ledger, artifact_root=tmp_path,
                        storage=s3, bucket=bucket,
                    ) == expected
            assert s3.list_objects_v2(Bucket=bucket)["Contents"][0]["Key"] == neighbor_key
            assert not folder.exists()
        with sessions.begin() as db:
            assert db.get(Profile, owner_id) is None
            assert db.get(ResumeParse, upload_id) is None
            assert db.get(Job, job_id) is not None
            assert db.get(Profile, neighbor_id).deleted is False
            marker = db.scalar(select(Profile).where(Profile.clerk_id == entry.clerk_id))
            assert marker.deleted and marker.email is None and marker.id != owner_id
            replay_restore_deletion(db, entry)
            assert db.get(AccountErasureRequest, owner_id).completed_at == now
        stale = ClerkUserEvent.model_validate({
            "type": "user.created",
            "timestamp": 1,
            "data": {"id": entry.clerk_id, "email_addresses": []},
        })
        assert synchronize_clerk_user(sessions, stale, "msg_restore_stale") == "ignored_deleted"
        with pytest.raises(IntegrityError), sessions.begin() as db:
            db.add(Upload(id=uuid4(), profile_id=owner_id, filename="late.pdf", digest="late"))
    finally:
        if restored is not None:
            restored.dispose()
        if restored_created:
            with admin.connect() as db:
                db.execute(text(f"DROP DATABASE {restored_name}"))
        admin.dispose()
        source.dispose()
