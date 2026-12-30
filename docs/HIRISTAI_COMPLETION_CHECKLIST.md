# HiristAI completion checklist

**Release goal.** A candidate can sign up, complete their profile, find a relevant job, approve and download tailored documents, apply on the employer’s site, confirm submission in HiristAI, and track the outcome.

| Owner | Scope |
| --- | --- |
| You | Backend APIs, database, workers, integrations, backend validation, deployment, and release sign-off |
| Co-developer | Web UI, frontend API integration, accessibility, responsive layouts, and browser acceptance |

## How phases move forward

Work on one phase at a time. Check off a task after verifying its expected outcome. A phase is complete when all its tasks and exit checks pass and you record the test result and sign-off in the [tracking log](#tracking-log). A failed, skipped, or blocked required check keeps the phase open and the next phase locked.

| Phase | Outcome | Initial status |
| --- | --- | --- |
| 1 | Sign-in and backend foundation | Expanded implementation in progress. Erasure remains disabled. See the [development policy](#approved-development-policy-and-follow-up-plan) |
| 2 | Trusted Job Search | Locked until Phase 1 passes |
| 3 | Candidate profile, matching, and documents | Locked until Phase 2 passes |
| 4 | Manual applications and tracking | Locked until Phase 3 passes |
| 5 | Scheduled sync and external integrations | Locked until Phase 4 passes |
| 6 | Staging and release | Locked until Phase 5 passes |

Update the status column as each phase starts or passes. Record backend and browser test results together. For an API handoff within a phase, link the endpoint and agree on inputs, outputs, and error states.

The [pre-implementation audit](HIRISTAI_PRE_IMPLEMENTATION_AUDIT.md) records what already exists, where a change is needed, and the evidence behind each decision. Use existing implementations for verification tasks. Present the file-level impact plan and obtain approval before each implementation phase. Audit and fixture results alone do not complete a phase.

## Current baseline

- [x] The checkout contains the Gateway, Core API, database models and migrations, worker tasks, and candidate web routes.
- [x] The checkout contains modules for job discovery, matching, resume preparation, applications, and tracking.
- [x] The latest Clerk sync code and migration `0022` are present in the checkout.

The baseline records what exists in source. The open items below track what still needs completion or fresh verification for this release.

## Phase 1. Sign-in and backend foundation

**Owner: You.**

Use the [Phase 1 testing guide](PHASE_1_TESTING.md) for manual steps, expected results, and evidence to record.

**Audit decision.** Start with verification of BE-01 through BE-04. Reuse Clerk, the current migration and webhook receipts, and the existing resume worker. BE-05 needs a consent and erasure design before implementation.

- [ ] **BE-01 · Verify Clerk in Chrome.** Test new signup, Google sign-in, sign-out, and routing to profile setup or the dashboard. Confirm that the signed-in browser can load its profile through the Gateway.
- [x] **BE-02 · Verify the Clerk migration and lifecycle.** The disposable pgvector PostgreSQL suite passed migration `0022`, identity lifecycle, replay, concurrency, and rollback checks. Configured Core readiness also returned 200 at the expected schema head. The actual Clerk instance callback remains part of the browser acceptance run.
- [ ] **BE-03 · Verify the runtime and resume worker.** Start Gateway, Core API, PostgreSQL, private storage, Redis, the required Celery workers, and one Beat scheduler. Confirm that a resume upload reaches the worker and a failed parse can be retried from the saved upload.
- [ ] **BE-04 · Verify candidate isolation with two accounts.** Cover profiles, private files, matching, drafts, tracker records, and background work.
- [ ] **BE-05 · Complete consent and account deletion.** Agree policy versions, withdrawal behavior, and retention. Extend the existing account disablement path with tracked erasure across database records, stored files, and connected-service tokens. Confirm that late worker retries respect deletion.

**Co-developer**

- [ ] **UI-01 · Sign-in and onboarding entry.** Verify signup and sign-in routing, the session-expired state, and a clear recovery path for auth failures.

**Exit checks**

- [ ] A fresh candidate signs in through Chrome and loads their profile through the Gateway. An expired session and a second candidate are denied access to that candidate’s private data.
- [ ] Staging applies the migration. Webhook replay produces one effective change, a failed resume parse retries from the saved file, and deleted test data stays deleted after queued work retries.

### Phase 1 file-level plan

Approval applies to this Phase 1 plan. Record the outcome of each step in the tracking log. Phase 2 stays locked until the Phase 1 exit checks pass and sign-off is recorded.

#### 1. Fresh Clerk signup, sign-in, and owner checks

- [ ] **Start with the existing code.** Use `docs/START_GUIDE.md`, `apps/web/app/auth/[action]/route.ts`, `apps/web/proxy.ts`, and `packages/auth/src/index.ts` to verify the same local hostname throughout. Start Web on `localhost` to match `APP_ORIGIN`. Confirm the Clerk development instance and Gateway target before deciding whether any code or configuration needs editing.
- [ ] **Use the existing Chrome browser.** Reuse the Clerk Dashboard and Supabase tabs when visible. They were not listed in the connected browser during planning. Use a disposable candidate and a signed-out HiristAI session without signing the operator out of either dashboard. In Clerk, correlate the test user's lifecycle and webhook receipt with Gateway and Core responses. In Supabase, inspect only the disposable data if the open project matches the PostgreSQL or private storage target. If Core uses another database, verify its migration and profile rows on the configured PostgreSQL target and use Supabase only for the services it actually hosts.
- [ ] **Pass the browser and identity checks.** Sign up to Profile Setup, sign out, sign back in to the dashboard, confirm the authenticated profile request returns 200, and test signed-out or revoked access. Use a second disposable candidate for cross-owner checks. Compare delivered and replayed webhook events against the existing receiver in `apps/api/src/modules/user/service.py` and fixtures in `apps/api/src/modules/user/tests/test_clerk_sync.py`. Keep the current `0022` result as the migration baseline. Change only the specific route, middleware, Gateway configuration, or UI if the test exposes a defect.

#### 2. PDF worker runtime

- [ ] **Prove the target runtime first.** Review `infrastructure/Dockerfile.python`, `packages/documents/pyproject.toml`, and the environment conventions in `apps/workers/README.md`. Verify the Docling version and compatible PDF model assets in the release worker image. If assets are missing, provision a pinned, compatible cache during the image build and make it readable by the runtime user. Record its size and offline startup requirements. Retain the previous image digest for rollback.
- [ ] **Keep the current parse flow.** Wire a local artifact location through `packages/documents/src/hirest_documents/docling_adapter.py` and worker config only if the existing Docling configuration cannot use the packaged cache. In `apps/workers/src/hirest_workers/tasks/resume.py`, distinguish a missing worker dependency from an unreadable upload if the current error path still conflates them. Preserve the upload ID, durable parse record, and existing retry behavior in `packages/database/src/hiristai_database/resume_jobs.py`. This work needs no database migration.
- [ ] **Pass deployed-image checks.** Extend the cases in `apps/workers/tests/test_workers_setup.py` and reuse `apps/api/src/modules/user/tests/test_resume_jobs.py`. Parse a synthetic text PDF and DOCX with model downloads disabled. Exercise a malformed file separately. Run Web → Gateway → Core → private storage → Beat and Celery → Parsed on the approved development targets. Simulate a transient storage failure and verify retry on the same saved upload.

#### 3. Versioned consent and tracked account deletion

- [ ] **Approve policy and contracts first.** Set the current terms, privacy, and AI consent versions. Define withdrawal, treatment of jobs already sent to a provider, legacy accounts without consent history, deletion timing, and what may be retained for backups, webhook replay, or audit. Proposed default: unknown AI consent requires an explicit choice before candidate-specific AI processing. Keep ordinary profile access available while collecting that choice.
- [ ] **Add consent to the user boundary.** Propose additive models in `packages/database/src/hiristai_database/models.py` or a user-owned model module, with a new Alembic revision after the confirmed head. Put owner-scoped read and update contracts in `apps/api/src/modules/user/routes.py` and `schemas.py`, with policy checks through a user-owned service or facade. Inventory all candidate-specific AI callers before wiring enforcement, including resume and cover-letter generation, matching and embeddings, application assistance, response classification, and follow-up or insight generation. Check again in workers immediately before processing. In `apps/web/app/(candidate)/profile-setup/page.tsx`, `apps/web/components/profile-editor.tsx`, and `apps/web/lib/profile.ts`, the co-developer owns the policy copy, controls, and recovery states.
- [ ] **Add one durable, owner-scoped deletion workflow.** Extend `apps/api/src/modules/user/service.py` so a confirmed account deletion or verified Clerk deletion event disables access and records one durable cleanup request. Propose `apps/workers/src/hirest_workers/tasks/account_deletion.py` and register it in `celery_app.py` and `queues.py` using the existing maintenance path. Delegate cleanup to the owning modules for uploads, resume artifacts, matching and embeddings, drafts, tracking, and integrations. Reuse private storage operations in `packages/database/src/hiristai_database/storage.py` and revocation logic in `apps/api/src/modules/integrations/application/integration_service.py`. Retry partial failures, preserve required replay protection with minimal retained data, and prevent stale tasks from recreating rows or artifacts. The co-developer owns confirmation and status UI.
- [ ] **Rehearse rollout and recovery.** Use an additive migration compatible with existing profiles and Clerk receipts. Unknown historical consent stays unknown. Pause new deletion admissions and forward-fix if rollout fails. Completed purges are irreversible and a code rollback cannot restore them. Run the existing user migration and Clerk tests plus focused cases for withdrawal, two-account isolation, replay, partial storage or provider failure, and job races. Delete only explicitly confirmed disposable accounts during acceptance testing. Verify the final state in the correct Clerk instance and the configured database and storage targets.

#### Approved development policy and follow-up plan

**Approved policy.** Use `terms-dev-v1.0`, `privacy-dev-v1.0`, and `ai-consent-dev-v1.0`. Publish immutable text for each version before configuring it. The AI version must match in Core and workers. Existing accounts get no fabricated consent. Missing, stale, or withdrawn AI consent blocks candidate-specific AI work and preserves ordinary profile use. Recheck queued work before sending it and discard results after withdrawal.

Verified identity deletion disables access immediately. The active-system erasure target is 24 hours from verification. Remove candidate-owned database records, source and generated objects, and connected-service credentials. Preserve shared companies and job listings. Keep only approved replay and operational metadata. Replay receipts expire after 30 days from receipt, minimal deletion audit records after 90 days from completion, and backups after 30 days from creation. Restoration must preserve deletion. Flag overdue or incomplete work for operator intervention. Development activation requires isolated evidence with designated disposable accounts. Production erasure remains disabled.

**Implemented locally.**

- The Docling image build pins the parser, provisions PDF assets, and passed its PDF/DOCX smoke test without networking. A separate offline run used the built image with current source, isolated Redis and PostgreSQL, and simulated S3. A synthetic PDF returned to Pending on a transient storage failure, then parsed on the second delivery of the same upload and appeared as Parsed in the profile API. The approved hosted worker and private storage path remains to be exercised.
- Migrations `0023_candidate_consent` and `0024_account_erasure_requests` add versioned choice history and a durable pending erasure record for a verified Clerk deletion. The new Core API reads and records choices and the identified candidate AI entry points check current consent before dispatch. Existing notification choices remain in the notification module. The migrations were exercised only on disposable PostgreSQL. The account request has no destructive executor.
- **Validation.** 80 passed and one opt-in renderer test skipped in the latest disposable PostgreSQL run covering identity, consent, migrations, matching, and resumes. Accessible Chrome did not list the Clerk or Supabase dashboards. Fresh browser signup and external cleanup were not run.

**Expanded implementation plan approved.**

1. **Immutable policy text and in-flight result handling.** Supply the three policy texts. Register text and versions in the user policy service and expose the exact text and version to Profile Setup. Extend `apps/api/src/modules/user/consent.py` and the candidate AI call sites to capture a consent event ID before dispatch and check that same authorization before applying or returning provider results. Ensure withdrawal followed by a fresh grant does not make the earlier authorization current again. This affects resumes, matching and embeddings, the resume evidence task, follow-ups, analytics, and applications. Treat browser actions already executed externally as outside local result suppression and verify which callbacks can be stopped.
2. **Durable erasure execution and provider outcomes.** Extend `0024` with a new additive revision for bounded claims, per-step completion, retry timestamps, sanitized failure codes, and completion time. Add the maintenance worker and module-owned cleanup routines for personal rows, caches, outbox work, uploads, artifacts, and connected credentials. Use deterministic object keys and retain progress until deletion is confirmed. Review the Google and Microsoft adapter contracts before promising remote token revocation. Google currently ignores HTTP errors and Microsoft disconnect removes local credentials without a remote revoke. Do not mark a required provider step complete without proof or an explicit approved policy for unsupported revocation.
3. **Replay and retention after restore.** Extend the cleanup scheduler and database maintenance with bounded purges based on receipt and completion timestamps. Design a minimal deletion ledger that survives restoration independently of the backup being restored. Apply it before restored databases, storage, or queues serve candidates or run tasks. Verify provider backup retention and object version or recovery windows against the 30-day requirement in the confirmed development targets. Record unsupported guarantees and keep activation gated if they affect the acceptance policy.
4. **Verification and rollback.** Use disposable PostgreSQL, Redis, and storage first to test partial storage/provider failures, retries, concurrent or duplicate deletion, withdrawal during processing, receipt and audit expiry, stale deliveries, and late worker writes. Rehearse backup restore with a deleted test account and verify shared jobs and another account survive. Use the existing Chrome browser for the approved Clerk and Supabase checks when their tabs are visible. Rehearse rollout without activating erasure and keep an operator pause and forward-recovery path. Request separate approval before any destructive operation against shared infrastructure.

**Expanded implementation results.**

- The [Development Terms](policies/terms-dev-v1.0.md), [Development Privacy Notice](policies/privacy-dev-v1.0.md), and [Optional AI Processing Consent](policies/ai-consent-dev-v1.0.md) are approved for development. Their effective date and publication remain pending. Runtime policy versions were not changed.
- Candidate AI work captures the current consent event before contacting the provider and checks that same event before applying results. Re-granting creates a new event and cannot authorize an older result. The browser gateway checks individual model calls. This does not undo any action already performed on an external site.
- Migration `0025_account_erasure_progress` adds claim leases, bounded retry scheduling, sanitized failure codes, step completion, and a replay receipt retention index. The read-only `src.modules.user.erasure` command reports queued, failed, overdue, and retention-expired counts. A test-only invocation verified bounded pruning of expired metadata while preserving the profile tombstone. Automatic retention purge and erasure are not wired into Beat.
- Google now provides a checked revocation path that requires HTTP 200. No live tokens were revoked. The Microsoft account-wide session revocation API is broader than a HiristAI disconnect. Verify the app-specific Microsoft procedure and provider expiry behavior before defining completion for that integration. [Google token revocation](https://developers.google.com/identity/protocols/oauth2/web-server#tokenrevoke) · [Microsoft session revocation](https://learn.microsoft.com/en-us/graph/api/user-revokesigninsessions) · [Microsoft delegated grant removal](https://learn.microsoft.com/graph/permissions-grant-via-msgraph?pivots=grant-delegated-permissions)
- **Restore gate remains open.** Identify the development database, storage bucket, backup type, recovery window, and inventory of manual exports. Supabase database backups do not include Storage API objects. That distinction does not verify the project's configured retention or external backup copies. Keep restored Core, workers, and queues isolated until an independently retained deletion ledger has been reconciled, matching accounts are disabled and cleaned, and verification confirms a deleted candidate cannot return while a second candidate remains intact. Only then bring the restored environment back into service. [Supabase database backups](https://supabase.com/docs/guides/platform/backups)
- **Still open.** The module-owned file, credential, and database cleanup handlers, durable independent restore ledger, retention scheduling, and an isolated restore rehearsal are required before activation. Exports now recheck account access immediately before writing generated artifacts. Complete cleanup must cover both the private bucket and the API host's per-profile local artifact directory. The requested dashboard tabs were not listed in connected Chrome. Fresh Clerk signup and the configured Supabase checks remain open.
- **Verification.** The final disposable PostgreSQL regression run passed 88 tests, with one opt-in renderer test skipped. Coverage includes the new migration, withdrawal followed by re-grant, duplicate claims, stale leases, partial failure and retry, incomplete-step protection, retention pruning, the deleted-owner export guard, and mocked Google revocation. No shared migration, cleanup job, restore, live provider revocation, or policy publication was performed.

#### Cleanup and restore implementation

- `0026_erasure_request_history` lets the audit request retain its original ID after candidate rows are removed. The cleanup runner records the independent ledger entry, removes bounded batches of private objects and local exports, handles connected services, then removes candidate-owned database rows. The database leaves a minimal disabled Clerk marker with a fresh internal ID to reject stale identity access and old foreign-key writes. Existing company and job rows are outside this cleanup.
- Private storage removal requires owner prefixes and an unversioned bucket. Unexpired upload claims defer cleanup. Unknown provider revocation outcomes retain the connection and leave erasure pending. The local ledger adapter writes immutable records. Production or hosted development needs a separately provisioned and verified ledger that survives a restore.
- The opt-in `ERASURE_RETENTION_AUDIT_ENABLED` schedule sends a read-only maintenance task hourly. A separate five-minute metadata prune requires the audit flag and `ERASURE_RETENTION_PRUNE_ENABLED` in both Beat and the worker. Both remain off. No account cleanup task is registered, no extra pruning privileges were granted, and no shared migration or live provider call was made.
- Disposable PostgreSQL completed a real logical dump and restore of a pre-deletion database. Replaying a separate filesystem ledger entry disabled the restored account. The cleanup runner removed its uploaded PDF, parsed data, and local artifact while preserving a neighboring profile and object and the shared job. A stale Clerk event and a late write using the old candidate ID were fenced. The final API regression run passed 90 tests with one renderer test skipped.
- Before activation, verify the configured database and bucket, complete the provider-specific revocation and backup retention checks, and rehearse the restore and reopen gate in the intended environment. Confirm cache and queue expiration and account for any additional artifact hosts. Clerk and Supabase dashboard tabs were not visible in connected Chrome during this pass. Phase 2 remains locked.

#### Hosted Clerk and Neon checks

- Follow-up in the existing Chrome Work window confirmed both signed-in tabs. Clerk showed the HiristAI development instance. Neon showed HiristAI's `production` branch, and its branch ID matched `NEON_BRANCH_ID` in Core configuration. Neon Backup & Restore displayed a **6-hour history window**, no snapshots, and no backup schedule. This confirms the current PostgreSQL recovery window. It does not confirm Object Storage or external backup retention. No restore or setting change was made on the active branch.

- A read-only SQL transaction reached Neon. Core's pooled runtime URL, direct migration URL, and the worker database URL identify the same target. Hosted Alembic was at `0022_clerk_identity_contracts`, while this checkout expects `0026_erasure_request_history`. No migrations were applied to that target.
- The Web and Gateway configurations used the same Clerk development instance. Its webhook subscribes to signup events, and its destination database was unverified. A separate Clerk test app was created in Chrome Work and still needs to be wired to an isolated stack. Fresh signup remains open.
- API and worker point to the same Neon Object Storage endpoint and bucket. The metadata request returned no versioning status and `404 NoSuchLifecycleConfiguration` for bucket lifecycle rules. These results do not establish how long the provider retains deleted objects or recovery copies. No objects were accessed or modified.
- Neon point-in-time restore passed on `phase1-restore-rehearsal`, a disposable schema-only branch. After removing one of two synthetic rows, the restore recovered both. The restored branch contained zero candidate profiles. The hosted deletion-specific restore using the independent ledger and the Object Storage recovery check remain open. Both retention flags were off in the worker configuration. [Neon history window](https://neon.com/docs/postgres/backup-restore/history-window) · [Neon instant restore](https://neon.com/docs/postgres/backup-restore/branch-restore)

## Phase 2. Trusted Job Search

**Owner: You.**

**Audit decision.** Reuse the canonical catalog, operator routes, company runner, and verification. Run a canary before writing another collector.

- [ ] **BE-06 · Validate one authorized employer source end to end.** Verify operator setup, scheduled collection, normalization, publication, source attribution, and the exact Apply link.
- [ ] **BE-07 · Verify the listing lifecycle.** Repeated scans avoid duplicates. Confirmed closures leave active search and preserve history. Failed or incomplete scans preserve the last known state.
- [ ] **BE-08 · Decide provider scope and verify each enabled source.** Resolve the PRD and Job Search specification cadence difference. Decide whether the wider curated catalog and automated discovery from an authorized directory are required for this release. Confirm permission, India eligibility, freshness, destination type, and rollout evidence. Keep JobSpy and remote feeds gated until their provider-specific release checks pass.

**Co-developer**

- [ ] **UI-02 · Job list and detail.** Connect the Jobs UI to the catalog. Display source, freshness, verification status, and the correct Apply destination.

**Exit checks**

- [ ] One authorized employer source runs on the staging schedule and produces a source-attributed opening visible to a signed-in candidate with the correct Apply link.
- [ ] Repeated scans produce one opening. Confirmed closure removes it from active search and retains history. A failed scan preserves the last known state, and sources without release approval remain disabled.

## Phase 3. Candidate profile, matching, and documents

**Owner: You.**

**Audit decision.** Reuse the matching APIs and Resume Studio. Focus additions on scan-before-parse, final content checks and package binding, and deployable export.

- [ ] **BE-09 · Complete candidate facts and preferences.** Candidates can review, correct, and confirm extracted facts. Preferences persist and refresh the right recommendations. Check remaining PRD gaps for profile history and target-company management.
- [ ] **BE-10 · Validate matching.** Use representative jobs to test eligibility rules, ranking, fit explanations, skill gaps, save and dismiss behavior, and reuse of unchanged scoring inputs.
- [ ] **BE-11 · Verify private uploads and parse recovery.** Validate and scan uploads before extraction. Confirm rejected files have an actionable outcome and supported files reach fact review.
- [ ] **BE-12 · Complete document approval and export.** Reuse the existing versions and renderer. Verify final grounding after edits and bind the resume, cover letter, and exact job snapshot. Package the renderer for the intended runtime and verify that PDF and DOCX exports match the approved content.

**Co-developer**

- [ ] **UI-06 · Profile and resume intake.** Connect upload and retry, extracted-fact review, and preference editing to the agreed APIs.
- [ ] **UI-07 · Matching.** Show fit reasons and skill gaps, connect save and dismiss actions, and preserve the selected job when handing it off for application preparation.
- [ ] **UI-03 · Resume Studio.** Connect document review, approval, and downloads to the selected job.

**Exit checks**

- [ ] An uploaded resume reaches fact review. A candidate corrects a fact, changes a preference, and sees refreshed matches. A hard eligibility failure is excluded and saved or dismissed matches persist after reload.
- [ ] A rejected upload never reaches generation. A tailored draft with an unsupported claim cannot be approved. Approved PDF and DOCX downloads match the package and retain the exact job snapshot.

## Phase 4. Manual applications and tracking

**Owner: You.**

**Audit decision.** Reuse drafts, approvals, and the tracker. The current external tracker creation and server-submit paths do not provide the required draft-bound manual confirmation.

- [ ] **BE-13 · Complete the manual application flow.** Preserve the selected job and approved package. The candidate applies on the employer’s site and confirms submission in HiristAI. Verify owner-scoped references and one Applied transition under retries and concurrent confirmations. Align the existing server-side submit route and UI with the manual release policy before beta exposure.
- [ ] **BE-15 · Verify tracking and follow-ups.** Test outcome updates, notes, interviews, time zones, calendar events, reminders, and notification preferences.

**Co-developer**

- [ ] **UI-08 · Application handoff.** Let the candidate open the employer’s site and confirm submission. Show Ready to apply and Applied as separate states.
- [ ] **UI-04 · Tracker.** Connect outcomes, notes, interviews, reminders, and notification preferences.

**Exit checks**

- [ ] Opening the employer site leaves the application Ready to apply. Confirming submission twice creates one Applied transition and retains the selected job and approved package.
- [ ] The candidate records an interview or outcome, sees it in the tracker timeline, and creates a reminder with the correct time zone and preferences.

## Phase 5. Scheduled sync and external integrations

**Owner: You.**

**Audit decision.** Reuse provider adapters, manual connection sync, response ingestion, and notification dispatch. Connect the scheduled tracking placeholder to real bounded work.

- [ ] **BE-14 · Complete scheduled tracking sync.** Replace the current success-only scheduled response with the intended sync behavior. Test retries, duplicate events, and failures visible to the operator.
- [ ] **BE-16 · Verify external integrations before enabling them.** Use consenting test accounts for Gmail and Outlook mail, Google and Microsoft Calendar, and live email delivery. Verify the required worker subscriptions and email provider runtime dependency. Cover disconnects, retries, and duplicate prevention. Record explicitly deferred providers.

**Co-developer**

- [ ] **UI-09 · Connected services.** Connect consent, connection status, disconnect, notification delivery preferences, and recoverable error states for integrations included in the release.

**Exit checks**

- [ ] Beat dispatches a real tracking sync in staging. An authorized event updates the intended tracker once, and a failed run is visible and can be safely retried.
- [ ] Each integration included in the release passes its real-provider checks. Verify mailbox sync and disconnect, calendar create/update/cancel, and one email delivery that respects preferences. Keep providers without release approval disabled and record their status.

## Phase 6. Staging and release

**Owner: You.**

**Audit decision.** Reuse the committed manifests, image, test suites, and smoke Compose files. Confirm the target deployment and CI configuration before changing them.

- [ ] **BE-17 · Make staging reproducible.** Verify clean installs, builds, migrations, and worker packaging. Run lint, type checks, tests, and migration checks in CI.
- [ ] **BE-18 · Verify monitoring and recovery.** Monitor API health, failed and queued work, source freshness, and AI spend. Rehearse backup restore, deployment rollback, and safe retries.
- [ ] **BE-19 · Run release acceptance.** Walk through signup to tracking together using fresh accounts and real staging APIs. Include a failed upload and retry, a cross-account access check, and repeated application confirmation. Smoke-test the enabled dashboard, analytics, alert, follow-up, reminder, and notification surfaces. Record the results, active features, and open blockers.

**Co-developer**

- [ ] **UI-05 · Browser acceptance.** Check loading, empty, error, and retry states. Verify mobile layouts, keyboard navigation, and the complete journey against real staging APIs.

**Exit checks**

- [ ] CI passes for the release build. A clean staging deployment and migration succeed. Backup restore and deployment rollback are demonstrated, and the operator can find and retry a failed worker task.
- [ ] You and your co-developer pass the complete browser walkthrough through application tracking, record the enabled features and test evidence, and sign off on release readiness.

## Deferred

- **Chrome extension.** Extension permissions, session exchange, ATS autofill, and multi-step form automation are future work. The web release uses the manual application flow in BE-13.

## Tracking log

| Phase | Task ID or exit check | Owner | Date | Result or blocker | Evidence |
| --- | --- | --- | --- | --- | --- |
| 1 | BE-01 / UI-01 · Authentication | You + co-developer | 2026-12-29 | Partial. Existing Clerk session reached Profile Setup in Chrome and the Gateway and Core returned 200 for the authenticated profile request. Fresh account creation, fresh sign-in, and sign-out remain open. | [Phase 1 results](#phase-1-verification-results) |
| 1 | BE-02 · Clerk lifecycle and migration | You | 2026-12-29 | Passed in disposable PostgreSQL. Configured Core reports the expected migration head. | 82 tests passed across the identity, profile, migration, and resume database suites. |
| 1 | BE-03 · Resume runtime | You | 2026-12-29 | Partial. An isolated Redis worker retried and parsed the same saved DOCX. PDF failed offline in the cached image because Docling model assets were missing. | [Phase 1 results](#phase-1-verification-results) |
| 1 | BE-04 / BE-05 · Isolation, consent, and erasure | You | 2026-12-29 | Partial. Profile security checks passed with signed fixtures. Cross-module live checks are open. Versioned consent and tracked account erasure require an approved implementation. | [Audit A1](HIRISTAI_PRE_IMPLEMENTATION_AUDIT.md#3-prioritized-findings) |

### Phase 1 verification results

- **Auth and profile.** Gateway tests passed (33). Clerk portal and web return-path checks passed in Vitest. Core health, Core readiness, and Gateway health returned 200. Gateway returned 401 for a signed-out profile request, and the dashboard redirected to login. Chrome then returned to Profile Setup using an existing Clerk session and displayed saved preferences and resume status. Gateway and Core both logged a 200 for the live authenticated profile read.
- **Local launcher.** With the web server bound to `127.0.0.1` and `APP_ORIGIN` set to `http://localhost:3000`, signup returned a Next.js proxy error. Rebinding to `localhost` returned 307 for both routes, with login returning to `/dashboard` and signup to `/profile-setup`. Fresh account creation, credential entry, sign-out, and session revocation are still open.
- **Migration and identity.** All 82 tests passed in the disposable pgvector PostgreSQL run with signed fixtures and simulated private storage. The suite covered profile access, migration upgrades and downgrade guards, webhook create/update/delete, replay, and resume claim recovery. No migration was applied to the configured development database.
- **Resume worker.** The cached Linux image ran current source with disposable Redis and PostgreSQL and simulated S3 storage. An injected transient storage error returned an upload to Pending. On retry, the same DOCX was parsed by Docling, stored in PostgreSQL, and returned as Parsed by the profile API. The combined PDF/DOCX worker test failed in the offline image. A separate check confirmed that DOCX parses and that PDF raises a missing-model-cache error. The read-only health probe returned zero overdue jobs for the configured worker database. Verify the intended image with provisioned Docling PDF assets and actual private storage before signing off.
- **Current code gap.** A Clerk deletion event disables the profile and preserves its data. Phase 1 needs policy decisions and implementation for versioned AI consent and tracked erasure. The verification pass made no application-code, migration, or environment file changes.

## References

### Consolidated release rules

The former readiness plan is consolidated here. Every release task records its owner and callers, affected API, event and database contracts, migration and rollback implications, security and consent boundaries, checks actually run, blocked checks and remaining risk. A beta claim requires a demonstrated candidate journey, source attribution and honest verification state, candidate-controlled final submission, owner isolation, recoverable retries, documented provider permissions, and a rollback path. Disabled or unverified providers remain disabled until their source-specific evidence and operational approval are recorded.

- Release readiness rules are consolidated above. Historical planning notes were reviewed before removal.
- [Product requirements](prd.md)
- [Job Search progress](job-search/PROGRESS.md)
- [Clerk identity synchronization](../apps/api/src/modules/user/README.md)
