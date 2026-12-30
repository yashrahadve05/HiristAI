from datetime import datetime
from enum import StrEnum
from uuid import UUID, uuid4

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class Profile(Base):
    __tablename__ = "candidate_profiles"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    clerk_id: Mapped[str] = mapped_column(unique=True)
    preferences: Mapped[dict | None] = mapped_column(JSONB)
    resume_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("candidate_uploads.id", name="fk_current_resume", use_alter=True)
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    email: Mapped[str | None]
    first_name: Mapped[str | None]
    last_name: Mapped[str | None]
    email_verified: Mapped[bool | None] = mapped_column(Boolean)
    # Clerk timestamps retain the provider's millisecond precision.
    clerk_created_at: Mapped[int | None] = mapped_column(BigInteger)
    clerk_updated_at: Mapped[int | None] = mapped_column(BigInteger)
    clerk_event_timestamp: Mapped[int | None] = mapped_column(BigInteger)
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    event_time: Mapped[int] = mapped_column(BigInteger, default=0)
    event_id: Mapped[str] = mapped_column(default="")
    deleted: Mapped[bool] = mapped_column(default=False)


class CandidateConsentEvent(Base):
    __tablename__ = "candidate_consent_events"
    __table_args__ = (
        CheckConstraint("kind IN ('terms', 'privacy', 'ai')", name="ck_candidate_consent_kind"),
        Index("ix_candidate_consent_lookup", "profile_id", "kind", "id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    profile_id: Mapped[UUID] = mapped_column(ForeignKey("candidate_profiles.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(16))
    version: Mapped[str] = mapped_column(String(120))
    granted: Mapped[bool]
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class AccountErasureRequest(Base):
    __tablename__ = "account_erasure_requests"

    # Keep the original request key after candidate rows are removed.
    profile_id: Mapped[UUID] = mapped_column(primary_key=True)
    requested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    next_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    claim_token: Mapped[UUID | None]
    claim_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    attempt_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    failure_code: Mapped[str | None] = mapped_column(String(48))
    completed_steps: Mapped[list[str]] = mapped_column(JSONB, default=list, server_default="[]")


class ClerkWebhookOutcome(StrEnum):
    APPLIED = "applied"
    IGNORED_STALE = "ignored_stale"
    IGNORED_DELETED = "ignored_deleted"
    IGNORED_UNCHANGED = "ignored_unchanged"
    NEEDS_RECONCILIATION = "needs_reconciliation"


class ClerkWebhookReceipt(Base):
    __tablename__ = "clerk_webhook_receipts"
    __table_args__ = (
        Index("ix_clerk_webhook_receipts_processed_at", "processed_at"),
        CheckConstraint(
            "event_type IN ('user.created', 'user.updated', 'user.deleted')",
            name="ck_clerk_receipt_event_type",
        ),
        CheckConstraint(
            "outcome IN ('applied', 'ignored_stale', 'ignored_deleted', "
            "'ignored_unchanged', 'needs_reconciliation')",
            name="ck_clerk_receipt_outcome",
        ),
        CheckConstraint("event_timestamp >= 0", name="ck_clerk_receipt_timestamp"),
        CheckConstraint(
            "object_updated_at IS NULL OR object_updated_at >= 0",
            name="ck_clerk_receipt_object_timestamp",
        ),
        CheckConstraint(
            "identity_hash IS NULL OR length(identity_hash) = 64",
            name="ck_clerk_receipt_identity_hash",
        ),
    )

    delivery_id: Mapped[str] = mapped_column(String(255), primary_key=True)
    event_type: Mapped[str] = mapped_column(String(32))
    # Receipts survive independently of profile creation and retention.
    clerk_id: Mapped[str] = mapped_column(String(255), index=True)
    event_timestamp: Mapped[int] = mapped_column(BigInteger)
    object_updated_at: Mapped[int | None] = mapped_column(BigInteger)
    outcome: Mapped[str] = mapped_column(String(24))
    identity_hash: Mapped[str | None] = mapped_column(String(64))
    diagnostic_code: Mapped[str | None] = mapped_column(String(64))
    processed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class Upload(Base):
    __tablename__ = "candidate_uploads"
    id: Mapped[UUID] = mapped_column(primary_key=True)
    profile_id: Mapped[UUID] = mapped_column(
        ForeignKey("candidate_profiles.id"), index=True
    )
    filename: Mapped[str] = mapped_column(String(255))
    digest: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )
    write_token: Mapped[UUID | None]
    write_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    # A committed attempt gives cleanup a durable key even if object storage times out.
    @property
    def key(self) -> str:
        return f"profiles/{self.profile_id}/{self.id}"


class ParseStatus(StrEnum):
    PENDING = "pending"
    PROCESSING = "processing"
    PARSED = "parsed"
    FAILED = "failed"


class ResumeParse(Base):
    __tablename__ = "resume_parses"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'processing', 'parsed', 'failed')",
            name="ck_resume_parse_status",
        ),
        Index("ix_resume_parse_status_due", "status", "next_attempt_at"),
    )

    upload_id: Mapped[UUID] = mapped_column(
        ForeignKey("candidate_uploads.id", ondelete="CASCADE"), primary_key=True
    )
    status: Mapped[str] = mapped_column(String(10), server_default="pending")
    attempt_count: Mapped[int] = mapped_column(server_default="0")
    next_attempt_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    dispatch_after: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    claim_token: Mapped[UUID | None]
    claim_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error_code: Mapped[str | None] = mapped_column(String(32))
    result: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))


from .application_models import (  # noqa: F401
    Application,
    ApplicationAnswer,
    ApplicationApproval,
    ApplicationDocument,
    ApplicationEvent,
    ApplicationQuestion,
    ApplicationRun,
    ApplicationVersion,
    CandidateAnswerBank,
    SubmissionReceipt,
)
from .integration_models import (  # noqa: F401
    IntegrationConnection,
    IntegrationCredential,
    IntegrationSyncCursor,
    IntegrationSyncRun,
    OAuthState,
    RecruitmentMessage,
    ResponseApplicationLink,
    ResponseClassification,
)
from .job_models import (  # noqa: F401
    Company,
    DiscoveryRun,
    Job,
    JobSource,
    JobSourceMapping,
    JobVerificationLog,
    OutboxEvent,
)
from .jobspy_models import (  # noqa: F401
    JobSpyBoardState,
    JobSpyFeedCheckpoint,
    JobSpyObservation,
    JobSpyPilotRun,
)
from .matching_models import (  # noqa: F401
    CandidateContextVersion,
    CandidateEmbedding,
    CandidateEvidence,
    CandidatePreferences,
    JobEmbedding,
    MatchEvaluation,
    MatchingRun,
    Recommendation,
    RecommendationFeedback,
    SkillTaxonomyEntry,
)
from .notification_models import (  # noqa: F401
    DigestRun,
    FollowupDraft,
    FollowupSchedule,
    JobAlertMatch,
    JobAlertRule,
    Notification,
    NotificationConsumerReceipt,
    NotificationDelivery,
    NotificationPreference,
    NotificationSchedule,
)
from .remote_feed_models import (  # noqa: F401
    RemoteFeedCheckpoint,
    RemoteFeedIndiaCheckpoint,
    RemoteFeedObservation,
    RemoteFeedOpening,
    RemoteFeedRun,
    RemoteFeedSource,
    RemoteFeedVerificationCheck,
    RemoteFeedVerificationEpoch,
)
from .resume_models import (  # noqa: F401
    CoverLetter,
    CoverLetterVersion,
    DocumentArtifact,
    Resume,
    ResumeAssessment,
    ResumeSuggestion,
    ResumeTemplate,
    ResumeVersion,
    TailoringRun,
)
from .tracking_models import (  # noqa: F401
    ApplicationNote,
    ApplicationTrackingRecord,
    Assessment,
    CalendarEventBinding,
    CalendarSyncCursor,
    CareerEvent,
    InterviewRound,
    RecruitmentOutcomeEvent,
)
