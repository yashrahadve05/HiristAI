# Phase 1 testing guide

Use this guide with the [completion checklist](HIRISTAI_COMPLETION_CHECKLIST.md#phase-1-sign-in-and-backend-foundation). You own the backend tests. Your co-developer owns UI acceptance and fixes. Ask for your explicit approval before an assistant runs a manual browser, dashboard, or hosted-environment test on your behalf.

## Set up the test environment

- Use the existing Chrome Work window for the Clerk and Neon dashboards. Keep the dashboard operator signed in and use a signed-out app session for candidate tests.
- Use the separate **HiristAI Phase 1 Signup Test** Clerk app, a disposable PostgreSQL database or schema-only Neon branch, a private test bucket, and isolated Redis queues. The Clerk test app exists and still needs to be connected to the test stack. Verify the Clerk webhook points to the test Gateway before creating any candidate.
- Check that Core's pooled runtime URL, the direct migration URL, and the worker database URL identify the same disposable database. Check Web and Gateway use the same test Clerk instance. For a local Web run, use `localhost` consistently and match `APP_ORIGIN`. Follow the [startup guide](START_GUIDE.md) and [database setup](../packages/database/README.md).
- Prepare two disposable candidates, A and B, a synthetic text PDF and DOCX, and one shared job fixture. Use a disposable provider account if testing credential revocation.
- Keep account erasure and both retention scheduler flags disabled. Run destructive checks only through the isolated fixture harness or a separately approved rehearsal. Keep the active Neon branch, shared queues, real accounts, and shared storage outside the test.

## Test steps

### BE-02 · Migration and webhook

1. On the disposable database, record the starting Alembic revision and apply the migrations through `0026_erasure_request_history`. Record the resulting revision and verify Core `/ready` returns 200. To test the upgrade from `0022`, start from that revision with synthetic existing data and confirm it survives without fabricated consent.
2. Run BE-01 to create candidate A, then find the Clerk `user.created` delivery, its Gateway response, the corresponding replay receipt, and the candidate profile on the disposable database. Repeat for a test profile identity update.
3. Replay the same signed delivery against the isolated endpoint. Expect a successful response, one effective profile change, and one receipt for that delivery. See the [Clerk synchronization procedure](../apps/api/src/modules/user/README.md#transactional-clerk-synchronization).

### BE-01 and UI-01 · Fresh access and onboarding

1. Start at `/auth/signup` while signed out. Create candidate A in the test Clerk instance and finish verification. Confirm arrival at Profile Setup, a 200 for the Gateway profile request, and a profile owned by A.
2. Sign out, then sign in again. Confirm the login returns to the signed-in dashboard flow. Exercise Google sign-in with a disposable Google identity if enabled for the agreed test environment.
3. Revoke only A's disposable session in Clerk or wait for it to expire. Confirm that the next protected request is denied, the UI offers a clear way to sign in again, and a fresh sign-in recovers access. The co-developer records the redirect, expired-session screen, and error recovery behavior.

### BE-03 · Resume worker and retry

1. Confirm Web, Gateway, Core, private storage, Redis, the resume worker, and one Beat scheduler are connected to the test environment. Record the worker image used.
2. As A, upload the synthetic PDF. Record the upload ID and follow it through storage and the worker until the profile shows `Parsed`. Repeat with the DOCX. Exercise a malformed file separately and check that its failure is visible.
3. Inject a transient storage failure with the isolated test harness. Restore storage access, then let the job retry from the saved upload. Confirm the upload ID is unchanged, no second upload was needed, and the parse reaches `Parsed`.

### BE-04 · Two-candidate isolation

1. Give A and B separate profiles, files, matches, drafts, and tracker records. Confirm each can see their own fixtures.
2. In A's session, exercise the normal app or Gateway requests against B's fixture IDs. Check every category for a denial or an owner-filtered result, and confirm B's records are unchanged. Repeat in the other direction and with a signed-out session.
3. With the isolated worker test harness, check that candidate-scoped tasks cannot read or write the other candidate's records. Record the result for each data category instead of treating one profile check as coverage for all of them.

### BE-05 · Consent, deletion, retention, and restore

1. Confirm the approved [terms](policies/terms-dev-v1.0.md), [privacy notice](policies/privacy-dev-v1.0.md), and [AI consent text](policies/ai-consent-dev-v1.0.md) have been published for the test rollout. Check that Core and workers use `ai-consent-dev-v1.0` and that the displayed texts match the versioned records.
2. Verify ordinary profile access with no AI consent. Test explicit opt-in, withdrawal before a queued job starts, withdrawal while a job is in flight, and a version change. Expect missing, withdrawn, or stale consent to block candidate-specific AI work. Expect an in-flight result authorized under an old consent event to be discarded even after a new opt-in.
3. In the isolated fixture harness, verify that a confirmed deletion immediately disables A, duplicate requests and webhooks produce one workflow, and a late job cannot recreate data. Inject a storage or provider failure and confirm the request stays pending, retries safely, and flags overdue work. After successful cleanup, verify A's candidate-owned records, files, and credentials are gone, while B and the shared job remain. Record evidence against the 24-hour active-system target. Any live provider revocation check requires a disposable credential and explicit approval.
4. Use aged fixtures to verify the receipt purge at 30 days from receipt and the minimal audit purge at 90 days from completion. Check scheduled task wiring in the isolated harness. Verify the provider's 30-day maximum backup retention separately for database history, snapshots or exports, and object storage recovery copies. Record any unsupported provider guarantee as a blocker.
5. Rehearse the deletion-specific restore on an isolated branch from a point before A's deletion. Keep it disconnected from user traffic and normal workers. Apply the independently stored deletion ledger and verify that A remains disabled, cleaned data stays gone, stale work is rejected, and B and the shared job survive. Verify object storage recovery separately before signing off.

## Starting evidence and sign-off

| Check | Evidence already recorded | Still to record |
| --- | --- | --- |
| BE-01 / UI-01 | An existing Clerk session loaded its profile. A separate Clerk test app was created. | Fresh signup, reauthentication, Google sign-in, expired-session behavior, and UI recovery. |
| BE-02 | Disposable PostgreSQL passed the Clerk lifecycle and migration suite. The matched hosted branch was observed at `0022`. | Migration through `0026` on the approved disposable target and fresh signup delivery with replay. |
| BE-03 | Offline PDF and DOCX parsing passed. An isolated run recovered the same saved PDF after a transient storage failure. | Test stack with the intended worker image and actual private test storage. |
| BE-04 | Local restore preserved a neighboring candidate. | Complete two-candidate checks across the app and workers. |
| BE-05 | Recorded API regression run had 90 passes and 1 skip. Local restore passed with a separate deletion ledger. Neon point-in-time restore recovered both synthetic fixture rows and returned zero candidate profiles. | Hosted deletion-specific restore, object-storage and backup retention, publication, provider outcomes, and scheduled cleanup verification. |

For each run, record the date, tester, commit or image, target branch, test ID, status (`Pass`, `Fail`, or `Blocked`), expected and observed result, and a redacted evidence link. Capture the failure and retest result before checking off an item. Leave secrets, session tokens, raw webhook bodies, and personal data out of the evidence.

Keep Phase 2 locked until both [Phase 1 exit checks](HIRISTAI_COMPLETION_CHECKLIST.md#exit-checks) pass and sign-off is recorded. Erasure activation is a separate decision.
