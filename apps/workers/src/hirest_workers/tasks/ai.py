"""Intelligence-pool Celery tasks (`ai` and `enrichment` queues) using packages/ai."""

from __future__ import annotations

import os
from typing import Any
from uuid import UUID

from celery import shared_task
from pydantic import BaseModel, Field

from hirest_workers.contracts import EvidenceExtractInput, TaskResult


class CandidateEvidence(BaseModel):
    """Structured evidence extracted from a candidate's resume."""

    headline: str = Field(min_length=2)
    skills: list[str] = Field(default_factory=list)
    years_experience: float | None = None
    roles: list[str] = Field(default_factory=list)


class EnrichedJob(BaseModel):
    """Structured job requirements extracted from an external job posting."""

    role_title: str = Field(min_length=2)
    seniority: str
    required_skills: list[str] = Field(min_length=1)
    remote_policy: str


@shared_task(name="hirest_workers.tasks.ai.extract_resume_evidence")
def extract_resume_evidence(raw_payload: dict[str, Any]) -> dict[str, Any]:
    """Extract structured candidate evidence from parsed resume text via AIGateway."""
    from hirest_ai import AIGateway, ModelTier, wrap_untrusted_text
    from hiristai_database.config import database_url
    from hiristai_database.engine import application_engine, make_sessions
    from hiristai_database.models import Profile, ResumeParse, Upload
    from sqlalchemy import select
    from src.modules.user.consent import candidate_ai_grant, may_store_candidate_ai_result

    payload = EvidenceExtractInput.model_validate(raw_payload)
    engine = application_engine(database_url(os.environ))
    sessions = make_sessions(engine)
    try:
        with sessions.begin() as db:
            result = db.execute(
                select(Upload.profile_id, ResumeParse.result)
                .join(ResumeParse, ResumeParse.upload_id == Upload.id)
                .join(Profile, Profile.id == Upload.profile_id)
                .where(
                    Upload.id == UUID(payload.artifact_id),
                    Profile.clerk_id == payload.user_id,
                    Profile.resume_id == Upload.id,
                    ResumeParse.status == "parsed",
                )
            ).one_or_none()
            grant = candidate_ai_grant(db, result.profile_id) if result is not None else None
            text = (result.result or {}).get("content") if result is not None else None
        if not text or grant is None or result is None:
            return TaskResult(task_id=payload.task_id, status="skipped").model_dump()
        wrapped = wrap_untrusted_text("resume_text", text)
        gateway = AIGateway.from_env()
        response = gateway.run_structured(
            prompt=(
                "Extract the candidate's headline, technical skills, estimated years of experience, "
                "and past job titles strictly from the resume below:\n\n"
                f"{wrapped}"
            ),
            response_schema=CandidateEvidence,
            tier=ModelTier.FAST,
        )
        with sessions.begin() as db:
            if not may_store_candidate_ai_result(db, result.profile_id, grant):
                return TaskResult(task_id=payload.task_id, status="skipped").model_dump()
            return TaskResult(
                task_id=payload.task_id,
                status="extracted",
                detail=f"Extracted {len(response.data.skills)} skills via {response.model_used}.",
                metadata={
                    "artifact_id": payload.artifact_id,
                    "evidence": response.data.model_dump(),
                    "tokens": response.usage.total_tokens,
                },
            ).model_dump()
    finally:
        engine.dispose()


@shared_task(name="hirest_workers.tasks.ai.enrich_job_listing")
def enrich_job_listing(task_id: str, job_id: str, raw_description: str) -> dict[str, Any]:
    """Enrich a normalized job listing using the versioned job_extraction v1 prompt."""
    from hirest_ai import AIGateway, ModelTier, wrap_untrusted_text

    gateway = AIGateway.from_env()
    response = gateway.run_prompt(
        prompt_id="job_extraction",
        version="v1",
        variables={"untrusted_job_text": wrap_untrusted_text("job_description", raw_description)},
        response_schema=EnrichedJob,
        tier=ModelTier.FAST,
    )
    return TaskResult(
        task_id=task_id,
        status="enriched",
        detail=f"Enriched job {job_id} via {response.model_used}.",
        metadata={"job_id": job_id, "enriched": response.data.model_dump()},
    ).model_dump()
