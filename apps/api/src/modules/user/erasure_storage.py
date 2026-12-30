"""Owner-scoped private-file cleanup for the disabled erasure workflow."""

from datetime import datetime
from pathlib import Path

from hiristai_database.models import Profile, Upload
from sqlalchemy import select
from sqlalchemy.orm import Session

from .erasure import ErasureClaim, require_current_erasure


def remove_private_files(
    db: Session, claim: ErasureClaim, now: datetime, storage, bucket: str, artifact_root: Path
) -> bool:
    """Remove a bounded batch from a confirmed unversioned bucket and local store."""
    require_current_erasure(db, claim, now)
    profile = db.get(Profile, claim.profile_id, with_for_update=True)
    if profile is None or not profile.deleted:
        raise ValueError("Candidate must be disabled before file cleanup.")
    if db.scalar(select(Upload.id).where(
        Upload.profile_id == profile.id, Upload.write_expires_at > now
    ).limit(1)) is not None:
        return False
    if storage.get_bucket_versioning(Bucket=bucket).get("Status"):
        raise ValueError("Bucket version history requires a separate cleanup policy.")

    complete = True
    for prefix in (f"profiles/{profile.id}/", f"artifacts/{profile.id}/"):
        page = storage.list_objects_v2(Bucket=bucket, Prefix=prefix, MaxKeys=5)
        for obj in page.get("Contents", []):
            key = obj["Key"]
            if not key.startswith(prefix):
                raise ValueError("Storage returned an object outside the candidate prefix.")
            storage.delete_object(Bucket=bucket, Key=key)
        if storage.list_objects_v2(Bucket=bucket, Prefix=prefix, MaxKeys=1).get("Contents"):
            complete = False

    folder = artifact_root / str(profile.id)
    if folder.is_symlink() or (folder.exists() and not folder.is_dir()):
        raise ValueError("Candidate artifact path is not a plain directory.")
    if folder.exists():
        for index, item in enumerate(folder.iterdir()):
            if index >= 25:
                return False
            if item.is_symlink() or not item.is_file() or item.suffix not in {".pdf", ".docx"}:
                raise ValueError("Unexpected entry in the candidate artifact directory.")
            item.unlink(missing_ok=True)
        folder.rmdir()
    return complete
