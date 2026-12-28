# HiristAI Project Readiness Plan

**Audience:** HiristAI founders and co-developers  
**Purpose:** coordinate the work required to turn the current project into a dependable product for real job seekers.  
**Product goal:** help candidates find relevant, trustworthy openings, prepare accurate applications, and understand what happened to each application.

> This is a working engineering and product handoff. Feature status describes code found in the repository and prior recorded checks; it does not certify production behavior. Confirm current source, environment and tests before taking ownership of a task.

## 1. What customer-ready means

HiristAI is customer-ready when a real candidate can complete the central journey reliably and safely:

1. Create and secure an account, understand data use and control their information.
2. Enter or confirm career facts and preferences.
3. Find useful, current openings and see where they came from and why they are shown.
4. Review and approve truthful, job-specific application documents.
5. Prepare a supported application in the candidate's own browser and make the final submission decision themselves.
6. See an accurate application history, update outcomes and retrieve the materials they approved.
7. Recover from failures without losing work or exposing private data.

The initial product target in the PRD is an India-first private beta for up to 100 active users. The larger scale target mentioned in hardening materials is a later benchmark, not proof that the beta is ready.

## 2. Current project snapshot

The repository contains a substantial foundation: API Gateway, FastAPI Core modules, database and migrations, workers, provider adapters, candidate web pages, and career-management features. The main release risk is integration and evidence: code existence does not demonstrate the entire user journey or reliable deployed operation.

### Implemented features

- [x] Turborepo/npm and Python uv monorepo foundation.
- [x] API Gateway, Clerk authentication integration, internal token verification and webhook handling.
- [x] PostgreSQL models/migrations, private object-storage integration, AI Gateway and document parsing.
- [x] Shared UI/auth packages and candidate web application.
- [x] Greenhouse, Lever and Ashby job provider adapters.
- [x] Company registry and operator administration UI.
- [x] Career-page extraction, job normalization, deduplication, classification and verification paths.
- [x] Company collection scheduling and bounded AI extraction fallback.
- [x] Job search, job detail and source-attributed discovery UI.
- [x] JobSpy staging/verification and remote feed collection paths, including India targeting.
- [x] Candidate profile onboarding, resume intake, evidence/preferences and matching context.
- [x] Deterministic and semantic matching, recommendations, skill gaps and feedback.
- [x] Resume Studio, templates, tailoring suggestions and cover-letter flows.
- [x] Application drafts, answer bank and browser form inspection/mapping library.
- [x] Application tracker, timeline, notes, interviews and assessments.
- [x] Gmail/Outlook Mail integration paths, recruitment response classification and correction flows.
- [x] Internal calendar/ICS, notifications, alerts, follow-ups, reminders, dashboard and analytics.

### Partially implemented or insufficiently verified

- [ ] Versioned candidate consent, withdrawal behavior and complete account erasure.
- [ ] Full owner isolation and real-auth end-to-end checks across APIs, jobs, documents, workers and integrations.
- [ ] Complete profile facts, confirmation/history, target-company preferences and reevaluation behavior.
- [ ] Upload security including malware scanning, parsing accuracy and confirmed facts.
- [ ] Grounding evaluation, immutable job-specific package binding and reliable PDF/DOCX export.
- [ ] Worker queue subscriptions, deployment packaging, retry visibility and operational recovery.
- [ ] Job-provider authorization, current configuration, source health and rollout evidence.
- [ ] Scheduled tracking sync (the scheduled wrapper currently has a placeholder result path).
- [ ] Live email notification delivery and Google/Microsoft Calendar authorization/synchronization.
- [ ] Browser automation safety, supported ATS coverage, form-change handling and uncertain outcomes.
- [ ] Monitoring, alerting, backup/restore, reproducible installation and full CI workflow.
- [ ] UI acceptance across loading, empty, error, retry, accessibility and responsive states.

### Not implemented or blocked

- [ ] Chrome extension workspace and user-facing extension flow were not found in tracked source.
- [ ] Candidate-specific target-company list/recommendation feature was not found; the operator company registry is different.
- [ ] Automated company discovery from a permitted input, including the deferred YC-related discovery work.
- [ ] SmartRecruiters adapter is not present in the active provider registry.
- [ ] Application submission policy needs resolution: the PRD says the candidate performs the final Submit click, while current server-side code can execute submission.
- [ ] Calendar live sync depends on user-authorized provider consent.
- [ ] Removing the legacy jobs module is deferred until callers, deployment use and rollout evidence are checked.

## 3. Product rules to preserve

- Candidate-approved facts are the only basis for factual resume/application claims. Unknown answers remain unknown until supplied by the candidate.
- Show job source and distinguish verified availability from unverified or provider-mediated listings.
- A failed or incomplete source check must not be treated as proof that a job expired.
- Keep candidate data private, tenant-scoped and out of unnecessary logs. Provide a clear deletion path.
- Use permitted provider access. Do not bypass login, CAPTCHA, OTP, assessments or other access controls.
- The candidate owns the final submission decision as specified by the PRD. Resolve the current server-submission conflict before enabling real submissions.
- Keep expensive AI and new collection paths safely disabled until their security and rollout gates pass.
- Preserve existing API/database/event contracts unless an approved plan identifies all callers and migration/rollback needs.

## 4. Work plan

Each task should have one owner, a reviewer, linked requirement IDs, a narrow scope, acceptance checks and a recorded result. Work affecting application code follows the repository's analyze → propose file-level plan → explicit approval → implement → validate process. This document itself does not approve code, database or operational changes.

### Phase A — Agree on the product and trust boundary

**Owners:** product/founder + engineering lead  
**Dependencies:** none  
**Outcome:** one agreed beta scope and clear candidate/operator authority.

- [ ] Resolve final-submit behavior (PRD AST-02, D6, APP-01) and document the allowed workflow.
- [ ] Decide consent policy versions, withdrawal, deletion completion window and backup retention (FND-03/04, D3).
- [ ] Decide which sources/providers may be used, evidence standards, geography rules and cadence (SRC-01/02, JOB-01/02, D1/D2).
- [ ] Define how salary, eligibility, missing facts and soft/hard preferences affect matching (MAT-01, D5).
- [ ] Define active user, success measures, support response and AI/operating budgets (OPS-03, D7).
- [ ] Name the trusted operator(s), source-approval owner and incident/recovery owner.

**Exit criteria:** decisions recorded in PRD/decision log; no unresolved P0 authority conflict.

### Phase B — Make the foundation reproducible and safe

**Owners:** platform/backend  
**Dependencies:** Phase A policies  
**Relevant records:** cleanup audit M0, CA-002/015/030; hardening issue register.

- [ ] Reproduce clean npm and uv installs using committed lock/manifest guidance.
- [ ] Verify package builds/imports in the intended worker and API images.
- [ ] Isolate tests from developer `.env` and local machine settings.
- [ ] Add/verify CI checks for lint, types, tests, builds and migration checks.
- [ ] Verify gateway rate-limit behavior during Redis failure and authenticated owner isolation.
- [ ] Verify all intended queue consumers, one Beat process, retries, timeouts and task failure visibility.
- [ ] Verify storage privacy, object access expiry/integrity, secret handling and deletion behavior.
- [ ] Review MCP identity and tenant boundary before exposing it to any multi-user caller.
- [ ] Close high-risk browser outbound URL/redirect protections and application approval/idempotency tests.

**Exit criteria:** a clean environment can install/build/test; security regression checks pass; failures are visible and recoverable.

### Phase C — Close Job Search for real candidates

**Owners:** Job Search/backend + data/platform  
**Dependencies:** Phase B; source permissions and D1/D2.

- [ ] Audit every provider independently: terms/authorization, endpoints, rate limits, fields, redirect destinations, availability and Apply evidence.
- [ ] Confirm operator-authenticated company onboarding and permission evidence.
- [ ] Reconcile company rolling-24-hour scheduling with the general-source schedule.
- [ ] Verify normalization, stable IDs, source provenance, duplicate policy and material revisions.
- [ ] Verify absence/expiry handling only after complete authoritative scans and configured repeated absences.
- [ ] Validate deterministic job classification and India/remote/work-authorization evidence against a labeled sample.
- [ ] Display clear trust labels and correct application destination behavior in candidate UI.
- [ ] Verify source failures, retry/backoff, circuit-breaker and operator recovery flow.
- [ ] Keep YC input and JobSpy boards disabled until each has approved evidence and an owner.
- [ ] Complete Job Search acceptance checks A1–A20 and a controlled, reversible canary.
- [ ] Inventory legacy `jobs` callers and deployment paths; propose removal separately only after compatibility evidence.

**Exit criteria:** authorized canary shows accurate, sourced, current postings; retries and expiry are safe; no unsupported listings are labeled verified.

### Phase D — Complete candidate facts, matching and resumes

**Owners:** candidate/resume backend + web  
**Dependencies:** Phase B and stable job contract.

- [ ] Complete profile editing for contact, employment, education, skills, certifications, work authorization, notice and salary expectations.
- [ ] Show provenance (candidate confirmed, resume extracted, missing), corrections and edit history.
- [ ] Add candidate target-company management and explainable recommendations if retained in beta scope.
- [ ] Ensure profile/preference changes refresh the right recommendations without duplicate AI work.
- [ ] Scan uploads before extraction; validate limits and safe failure behavior.
- [ ] Test representative multi-column, long, malformed and scanned files supported by policy.
- [ ] Benchmark matching using labeled examples; document relevance and cost limits.
- [ ] Test grounding against invented titles, employers, dates, credentials and skills; unsupported claims must block approval.
- [ ] Bind approved resume, cover letter, job snapshot and provenance to an immutable package version.
- [ ] Verify rendered PDF/DOCX content against approved content, downloads, integrity and deletion.
- [ ] Test cross-user isolation and real candidate journey with test accounts.

**Exit criteria:** candidate can correct/approve facts, receive explainable matches and approve/download a truthful package for one job.

### Phase E — Deliver candidate-controlled application preparation

**Owners:** extension + applications + browser automation  
**Dependencies:** Phase A final-submit decision, Phase B safety, Phase D approved package.

- [ ] Define extension permissions, trusted session exchange, expiry and logout/revocation behavior.
- [ ] Build and package extension entry points and supported-site detection.
- [ ] Implement the agreed first ATS adapters and fixture coverage (PRD names Greenhouse, Lever and Workday).
- [ ] Map only candidate-approved facts and the selected immutable package.
- [ ] Leave unknown or ambiguous high-impact answers for the candidate.
- [ ] Preserve progress on supported multi-step forms and attachments.
- [ ] Stop safely for CAPTCHA, OTP, assessment, identity verification or unsupported forms.
- [ ] Keep final review visible and preserve the candidate's final decision.
- [ ] Record non-sensitive run evidence, completion, needs-attention and failures.
- [ ] Test changed jobs/packages, retries, duplicate runs and post-action uncertain outcomes.

**Exit criteria:** controlled test accounts reach final review on supported forms; unsupported forms remain safe; submission evidence is not fabricated.

### Phase F — Complete tracking and career workflows

**Owners:** applications/tracking/integrations/workers  
**Dependencies:** Phase E's submission evidence contract.

- [ ] Mark an application submitted only after explicit candidate confirmation or approved supported evidence.
- [ ] Make duplicate confirmation idempotent and preserve exact job/package versions.
- [ ] Implement and test scheduled tracking synchronization; remove silent placeholder behavior.
- [ ] Verify response classification correction/link/unlink and event-to-tracker transitions.
- [ ] Complete interview, reminder, timezone and calendar workflows.
- [ ] Obtain explicit test-user consent for Google/Microsoft Calendar and verify create/update/cancel behavior.
- [ ] Test Gmail/Outlook cursor expiry, disconnect/revoke, resync and duplicate prevention.
- [ ] Verify notification preferences and email delivery, including failures and retries.
- [ ] Verify account deletion across these records and external tokens.

**Exit criteria:** candidate can retrieve original materials, track outcomes and control connected services; duplicate or late events cannot corrupt state.

### Phase G — Candidate UX and beta operations

**Owners:** web/product design + platform + support/operator  
**Dependencies:** stable backend contracts; may run alongside phases C–F in independently scoped UI work.

- [ ] Refine onboarding, consent and profile completion.
- [ ] Refine jobs and recommendations: source, fit explanation, freshness, status and safe Apply action.
- [ ] Refine resume review/approval and application preparation states.
- [ ] Refine tracker, interview, calendar and notification flows.
- [ ] Add polished loading, empty, retry, unsupported and failure states.
- [ ] Check keyboard navigation, focus, contrast and responsive layouts.
- [ ] Define analytics metrics and ensure no unnecessary personal content is logged.
- [ ] Create operator views for source health, queues, failed jobs and safe retries.
- [ ] Prepare privacy/support docs, incident process, backup/restore and rollback runbooks.
- [ ] Run a 100-active-user beta load and recovery exercise against the intended architecture.

**Exit criteria:** candidate can finish the journey without engineering assistance; operator can diagnose and recover expected failures; privacy and rollback are documented.

## 5. Two-person work split and rapid schedule

**Target:** a limited, demonstrable MVP by 29–30 December 2026. This is not a promise of full commercial or production readiness. The Chrome extension, broad ATS support, full security/compliance review, 100-user load validation and production launch should not be claimed complete unless implemented and demonstrated.

### Ownership split

| Workstream | Owner | Responsibilities | Coordination |
|---|---|---|---|
| A — Entire frontend/UI | Co-developer | Own all `apps/web` work: candidate routes, layouts, components, responsive design, accessibility, loading/empty/error/retry states, visual consistency, UI tests and browser walkthrough. Own frontend integration of stable API contracts. If frontend tasks are complete, help with frontend-adjacent integration, test fixtures or documentation—not backend changes without coordination. | Agree API request/response behavior with you before changing clients. Send defects with route, steps, expected/actual behavior. |
| B — Backend and fixes | You | Own Core API, Gateway, workers, database, provider/configuration and infrastructure fixes: auth/ownership, source/job correctness, candidate/resume/application contracts, scheduled tracking, reliability and backend tests. Keep security/data changes within approved scope. | Tell A about contract changes before editing; include migration/backfill/rollback notes and exact checks. |
| Shared — Product/integration/release | Both | Decide MVP scope and final-submit policy; review each other's work; run the integrated candidate journey; record blockers and evidence. | One person is accountable for each task. Avoid concurrent edits to the same files or contracts. |

### Balance rule

The co-developer owns the complete UI scope, which may be larger than the backend work. Do not invent extra backend features to make the task counts look equal. You should take the deeper backend and reliability items; after UI essentials are complete, the co-developer can take browser-based integration verification, UI test coverage, API contract documentation, accessibility/responsive audit and fixing frontend integration defects. You retain backend fixes and backend test ownership.

### Day 1 — 28 December: agree and stabilize

**Joint kickoff (60–90 minutes)**

- [ ] Choose the minimum candidate journey and one permitted job-source path to demonstrate.
- [ ] Resolve the final Submit behavior. The PRD says the candidate submits personally; keep automated final submission disabled unless product scope is explicitly changed and security reviewed.
- [ ] Agree which provider paths are authorized for this MVP. An adapter's presence is not authorization.
- [ ] Freeze shared API/database/event contracts for the day and assign each task to one owner.
- [ ] Write acceptance checks and choose a test account/environment.

**A — Co-developer, frontend/UI**

- [ ] Start the app with the documented guide; record environment blockers.
- [ ] Walk through sign-in, profile setup, job discovery/detail, resume review and tracker.
- [ ] Fix the most visible issues that fit existing API behavior: navigation, validation, loading/empty/error/retry states, accurate source/verification wording and broken interactions.
- [ ] Check responsive behavior, keyboard navigation and focus for the selected journey.
- [ ] Run relevant frontend checks and report exact results/skips.

**B — You, backend/fixes**

- [ ] Inspect callers and owning specs before editing backend behavior.
- [ ] Check auth and owner-scoping for profile, jobs, resume artifacts and application/tracker routes.
- [ ] Check job source attribution and verified/unverified behavior for the selected source.
- [ ] Review resume approval/package/export path and identify a concrete broken contract or missing validation.
- [ ] Check the scheduled tracking task; remove misleading success behavior or implement the narrow safe fix if feasible.
- [ ] Run focused backend/worker tests for touched code and capture outcomes.

**Integration checkpoint (end of Day 1)**

- [ ] Bring both branches/changes together and resolve conflicts.
- [ ] Verify frontend requests still match backend contracts.
- [ ] Rerun checks affected by integration and update the status table below.

### Day 2 — 29 December: complete and validate the MVP slice

**A — Co-developer, frontend/UI**

- [ ] Finish critical UI defects and polish for the selected journey.
- [ ] Check real API responses where available; remove mock-only assumptions from acceptance claims.
- [ ] Verify profile, job detail, resume review and tracker states in a clean browser session.
- [ ] Document remaining UI defects and whether they block a candidate.

**B — You, backend/fixes**

- [ ] Fix the highest-impact confirmed backend defect within the agreed contract.
- [ ] Check invalid input, unauthorized ownership, retries/idempotency and dependency failure for the touched path.
- [ ] Verify relevant worker queues/schedules; document any path that cannot be validated.
- [ ] Confirm migrations and rollback requirements before touching a shared database.
- [ ] Keep unconfirmed sources disabled and document provider-specific evidence.

**Shared candidate acceptance run**

- [ ] Candidate can sign in and complete minimum profile setup.
- [ ] Candidate sees a permitted source-attributed opening with honest freshness/verification status.
- [ ] Candidate can inspect fit rationale, or use basic search if personalization is unavailable.
- [ ] Candidate can review a document and identify confirmed vs unresolved facts.
- [ ] Candidate can prepare/track an application without it being falsely marked submitted.
- [ ] Errors explain next steps; retries do not duplicate records or lose work.
- [ ] Scoped owner-isolation checks pass and all remaining gaps are written down.

### 30 December, if available

- [ ] Fix integration regressions from Day 2, rerun impacted checks and repeat with a clean test account.
- [ ] Review provider flags, secrets, DB revision and rollback before a deployment.
- [ ] Publish a short internal release note with supported journey, limitations and disabled features.

### Defer past the deadline

- [ ] Chrome extension development unless working code already exists and is verified.
- [ ] Broad ATS/custom-form support, SmartRecruiters and automated YC/company discovery.
- [ ] Activating JobSpy or remote providers without source-specific authorization/release evidence.
- [ ] Full production claims for deletion, live calendar/email sync, MCP, monitoring, backup/restore and scale before their acceptance checks pass.
- [ ] Legacy module removal and broad refactors.

With only one day, aim for an internal demo of an existing path. If the acceptance run fails, keep access limited and call it an internal preview. A customer-ready release still requires the checks in section 8.

### Rapid task board

| Priority | Task | Owner | Status | Acceptance |
|---|---|---|---|---|
| P0 | Decide final-submit policy, MVP scope and enabled sources | Both | Not started | Written decision; no unsafe submission/provider activation |
| P0 | Verify auth/owner isolation for selected journey | You | Not started | Negative cross-user checks on touched routes |
| P1 | Fix selected journey UI and states | Co-developer | Not started | Clean browser walkthrough; errors/empty/loading are clear |
| P1 | Verify job freshness, provenance and source policy | You | Not started | Selected provider path's evidence documented |
| P1 | Verify resume approval/export contract | You | Not started | Candidate can review package; unsupported claims not silently approved |
| P1 | Integrate frontend against actual API | Co-developer + you | Not started | Request/response compatibility and integrated browser run |
| P1 | Verify tracker state and scheduled behavior | You | Not started | No false applied status; no silent scheduled success |
| P1 | Final acceptance run and release note | Both | Not started | Steps, results, blockers and environment recorded |

## 6. Definition of done for a co-developer task

Before implementation, include:

- **Task ID and PRD IDs:** e.g. `JOB-02`, `OPS-01`.
- **User outcome:** what a job seeker or operator can do after the change.
- **Current owner and callers:** routes, workers, clients, packages and downstream consumers.
- **Scope and exclusions:** exact files/behavior expected; do not expand scope silently.
- **Contracts/data:** endpoint, event, model and migration effects; backfill and rollback when relevant.
- **Security:** ownership, consent, untrusted inputs, outbound network, privacy/logging and feature flags.
- **Acceptance checks:** success, invalid input, unauthorized access, retry/failure and UI states.
- **Owner/reviewer and dependency:** one implementer and one reviewer; list required decisions.

After implementation, report:

- Files and contracts changed.
- Commands/checks actually run and their exact outcomes.
- Checks skipped or blocked, with reason.
- Data migration/rollback and runtime steps if applicable.
- Updated tracker row, remaining risk and next task.

Do not mark a provider verified without probing the relevant authorized path. Do not call a feature production-ready based only on a unit test or source presence.

## 7. Suggested task board

| Priority | Task | Owner | Status | Acceptance reference |
|---|---|---|---|---|
| P0 | Resolve final-submit policy and consent/deletion decisions | Product/founder | Not started | PRD D3/D6, FND-03/04, AST-02 |
| P0 | Audit owner isolation, MCP and application submission security | Backend/security | Not started | FND-01/03, OPS-02, AUTO issues |
| P1 | Reproduce clean installs and establish CI | Platform | Not started | CA-002/015/030, M0 |
| P1 | Verify worker queues and scheduled tracking | Worker/backend | Not started | OPS-01, AP-09 |
| P1 | Verify job provider permissions and source lifecycle | Job Search | Not started | SRC-01/02, JOB-01/02, A1–A20 |
| P1 | Candidate facts, preferences and target-company scope | Candidate/web | Not started | CAN-01/02 |
| P1 | Upload scan, grounding and approved package export | Resume/backend | Not started | RES-01/02/03 |
| P1 | Build extension after policy agreement | Extension/apps | Not started | AST-01/02 |
| P1 | Submission evidence, tracker and account deletion E2E | Applications/platform | Not started | APP-01/02, FND-04 |
| P1 | Candidate UX/accessibility/error-state review | Web/product | Not started | All user surfaces |
| P1 | Beta monitoring, recovery, backup and load rehearsal | Platform/operator | Not started | OPS-03, D7 |
| P2 | Authorized YC discovery and SmartRecruiters evaluation | Job Search | Deferred | Separate product/security approval |
| P2 | Legacy module retirement | Backend | Deferred | M6 evidence + separate M7 approval |

## 8. Release checklist

- [ ] Every Foundation and A–D PRD gate has a recorded demonstration.
- [ ] No P0 trust, privacy, authorization or submission issue remains open.
- [ ] Candidate data and artifacts are isolated, encrypted/private as configured, and deletable.
- [ ] Source permissions, freshness, location/eligibility and Apply-link evidence are clear to users.
- [ ] Resume output is grounded in candidate-approved facts and bound to a job snapshot.
- [ ] Supported application preparation stops at candidate-controlled final review.
- [ ] Errors, retries, queues, AI usage and provider health are observable to operators.
- [ ] Database migrations and deployment/rollback steps have been exercised in a safe target-like environment.
- [ ] Clean installs, builds, types, lint and relevant suites pass; skips are explained.
- [ ] Browser E2E covers real authentication and representative end-to-end journeys.
- [ ] Accessibility and responsive checks pass on key candidate workflows.
- [ ] Backup/restore, incident handling and support ownership are documented.
- [ ] Beta measures and cohort definition are agreed.

## 9. Current evidence and limits

The repository tracker records historical results including a Core offline run of 317 passed/20 skipped, worker and frontend checks, Job Search fixtures, isolated JobSpy rehearsals, and historical development-environment remote-feed observations. The same records also note an unresolved clean locked install, a browser test portability failure, mocked-auth limits, provider permission gaps and unverified deployment behavior. Treat these as dated evidence, not a fresh release certificate.

**Next handoff:** choose one task from the rapid task board, verify its current code and dependencies, write a file-level implementation proposal and acceptance checks, then update this document and the master tracker after completion.

## 10. References in this repository

- [Private beta PRD](prd.md)
- [Development plan](development-plan.md)
- [Architecture](architecture.md)
- [Code standards](code-standards.md)
- [Project context](context.md)
- [Job Search specification](job-search/SPEC.md)
- [Job Search progress](job-search/PROGRESS.md)
- [Job Search acceptance criteria](job-search/ACCEPTANCE_CRITERIA.md)
- [Hardening issue register](hardening/issue-register.md)
- [Cleanup audit](../CLEANUP_AUDIT.md)
