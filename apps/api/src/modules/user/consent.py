"""Candidate consent shared by the owning API and its consumers."""

import os
from collections.abc import Callable
from typing import Any
from uuid import UUID

from hiristai_database.models import CandidateConsentEvent, Profile
from sqlalchemy import select
from sqlalchemy.orm import Session

POLICY_ENV = {
    "terms": "HIRISTAI_TERMS_VERSION",
    "privacy": "HIRISTAI_PRIVACY_VERSION",
    "ai": "HIRISTAI_AI_CONSENT_VERSION",
}


def policy_version(kind: str) -> str | None:
    version = os.environ.get(POLICY_ENV[kind], "").strip()
    return version if 0 < len(version) <= 120 else None


def latest_choice(db: Session, profile_id: UUID, kind: str) -> CandidateConsentEvent | None:
    return db.scalar(
        select(CandidateConsentEvent)
        .where(CandidateConsentEvent.profile_id == profile_id, CandidateConsentEvent.kind == kind)
        .order_by(CandidateConsentEvent.id.desc())
        .limit(1)
    )


def candidate_ai_grant(db: Session, profile_id: UUID) -> int | None:
    version = policy_version("ai")
    if version is None:
        return None
    choice = db.execute(
        select(CandidateConsentEvent.id, CandidateConsentEvent.granted, CandidateConsentEvent.version)
        .join(Profile, Profile.id == CandidateConsentEvent.profile_id)
        .where(
            Profile.id == profile_id,
            Profile.deleted.is_(False),
            CandidateConsentEvent.kind == "ai",
        )
        .order_by(CandidateConsentEvent.id.desc())
        .limit(1)
    ).one_or_none()
    return choice.id if choice is not None and choice.granted and choice.version == version else None


def allows_candidate_ai(db: Session, profile_id: UUID) -> bool:
    return candidate_ai_grant(db, profile_id) is not None


def may_store_candidate_ai_result(db: Session, profile_id: UUID, grant: int) -> bool:
    """Serialize application of a result with withdrawal and account disablement."""
    if db.scalar(select(Profile.id).where(Profile.id == profile_id).with_for_update()) is None:
        return False
    return grant == candidate_ai_grant(db, profile_id)


class ConsentCheckedBrowserGateway:
    """Check each browser model request and discard replies from an expired grant."""

    def __init__(self, gateway: Any, is_current: Callable[[], bool]):
        self.gateway = gateway
        self.is_current = is_current

    def _call(self, method: Callable[..., Any], **kwargs: Any) -> Any:
        if not self.is_current():
            raise RuntimeError("Candidate AI consent changed.")
        result = method(**kwargs)
        if not self.is_current():
            raise RuntimeError("Candidate AI consent changed.")
        return result

    def run_tools_turn(self, **kwargs: Any) -> Any:
        return self._call(self.gateway.run_tools_turn, **kwargs)

    def run_structured(self, **kwargs: Any) -> Any:
        return self._call(self.gateway.run_structured, **kwargs)
