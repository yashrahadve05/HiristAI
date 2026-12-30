# Candidate authentication and profile setup

Clerk hosts login and signup. Next.js renders setup and the dashboard. Express verifies the Clerk session and signs a short-lived internal token. The FastAPI user module verifies that token and selects the candidate by its subject.

## Configure development

1. Use the development instance of Clerk application `app_3MVmWVvx42ZSCMKOx1WOkVLhX4b`. Enable the desired signup methods in its Account Portal and allow the web return URL (locally, `http://localhost:3000/dashboard`). Get the Account Portal origin and both development API keys from that instance.
2. Use `apps/web/.env.example` as the template for `apps/web/.env.local`. Use the same web hostname for the app origin, return URL, and authorized party. Set the gateway URL before building the web app.
3. Add missing values from `apps/api-gateway/.env.example` to the gateway environment. Include `users` in `CORE_SERVICE_NAMES`, point `CORE_API_URL` at FastAPI on port 4001 and configure the Clerk keys and authorized web origin. Retain the existing internal signing key, issuer, audience and key ID.
4. Use `apps/api/.env.example` for `apps/api/.env`. Set the development branch's pooled database URL, the gateway JWKS endpoint, issuer and audience. Use the existing private résumé bucket and branch-scoped storage credentials. Follow the [database package setup](../../../../../packages/database/README.md).
5. In the Clerk Dashboard's Webhooks section, add the public gateway's HTTPS URL ending in `/webhooks/clerk`. Subscribe to `user.created`, `user.updated` and `user.deleted`. Store its signing secret in the gateway's `CLERK_WEBHOOK_SIGNING_SECRET`. For local deliveries use a development tunnel to the gateway. Keep the Core receiver private.

## Run locally

The API can serve authenticated profile reads and preference changes before résumé storage is configured. Upload requests return HTTP 503 until the bucket and S3 settings are supplied. After updating the API environment, restart it to load those settings. New signups enter profile setup. Direct login opens the dashboard, where candidates can also save preferences and upload a résumé. After a successful upload the dashboard shows the new résumé and its parsing status. If an upload fails, the form displays the error and keeps the selected file and upload ID for retry.

Apply the package-owned migration to the intended development database before starting Core. From `apps/api`, run the following.

```sh
uv sync --locked
uv run --locked uvicorn src.main:app --host 127.0.0.1 --port 4001
```

From the repository root, install the npm workspace dependencies and run `npm run build --workspace @hiristai/auth`. Start `npm run gateway:dev` and `npm run dev --workspace web` in separate terminals.

## Test the backend independently

### Transactional Clerk synchronization

The public Gateway verifies the signature with Clerk's `verifyWebhook` helper and forwards the exact body to `POST /internal/webhooks/clerk`. Core verifies the Gateway service JWT, its exact scope and its delivery ID before calling `service.synchronize_clerk_user`. The user module's repository reuses the shared onboarding upsert and profile lock. Identity changes and one immutable delivery receipt commit in the same PostgreSQL transaction; Core returns `{"received": true}` only after commit. There are no provider calls, notifications or worker dispatches inside that transaction.

Create/update events project names, the email selected by `primary_email_address_id`, its verification status, and provider timestamps. Missing verification remains unknown. An explicitly null name clears it; omitted name fields in older payloads preserve existing names. Preferences, completion state, internal UUID and résumé relationships are preserved during identity updates. Onboarding may create the profile before the webhook arrives; both paths converge on the unique Clerk ID.

Ordering compares `data.updated_at` first and the event `timestamp` second, using the event timestamp when the object timestamp is absent. Delivery IDs deduplicate events; their lexical order does not establish freshness. Equal versions with equal projected identity are harmless. Conflicting equal versions and an unresolved primary-email reference produce a `needs_reconciliation` receipt with a fixed diagnostic code, without overwriting the identity or advancing its version. For pre-0022 profiles with only the old object clock, an equal object clock is treated as ambiguous. A newer event can establish both clocks. The bounded operator reconciliation workflow is a later milestone and is not scheduled automatically yet. See [Clerk's delivery guarantees](https://clerk.com/docs/guides/development/webhooks/overview#delivery-guarantees).

Exact replays preserve the original receipt and do not repeat the identity update. Reusing a delivery ID for different typed event data returns HTTP 409. Database failures, including commit failures, roll back the identity and receipt together and return Core HTTP 503. The existing Gateway maps unsuccessful Core delivery to HTTP 502 so Clerk can retry. Error responses omit database diagnostics and payload contents. Apply `0022_clerk_identity_contracts` and grant the runtime role receipt access as described in the [database guide](../../../../../packages/database/README.md) before running the updated Core. No new secrets or dependencies are required.

Deletion marks the profile disabled and records the delivery receipt in the same transaction. The profile, current résumé reference and application history stay linked to the existing internal ID. Later events cannot reactivate the account. Core rejects candidate sessions for disabled accounts, and candidate workers check account status before starting new work. A résumé parse that loses its claim or finishes after account deletion cannot publish a success event.

From `apps/api`, run the focused integration suite with Docker running:

```sh
uv run --locked pytest src/modules/user/tests -q --run-postgres
```

The suite uses disposable PostgreSQL and generated service-token fixtures. It covers delayed onboarding, identity updates, duplicates, ordering conflicts, concurrent deliveries, service-token rejection, and rollback/retry after a deferred commit failure. Live Clerk deliveries and the configured application database require separate verification.

From the repository root, run `npm run test:integration --workspace @hiristai/database` with Docker running. The suite starts disposable PostgreSQL, applies the migration and uses signed fixtures and simulated S3 storage. Set `PGBIN` to use an installed PostgreSQL test cluster. Run `npm run gateway:test` for the gateway suite.

To test live, send a current development Clerk session token as a Bearer token to the gateway using a private HTTP client environment.

| Request | Contract |
| --- | --- |
| `GET /api/v1/users/profile` | Returns preferences, the active résumé, and the completion flag. A new candidate receives `complete: false`. An active résumé includes `parsing: { status }`, or `parsing: null` for uploads from before rollout. |
| `POST /api/v1/users/profile` | Saves or edits preferences using the JSON below. |
| `POST /api/v1/users/profile/resume` | Send raw PDF or DOCX bytes with the file's MIME type, a UUID in `X-Upload-Id`, and a URL-encoded filename in `X-File-Name`. For replacements, include the current résumé ID in `X-Previous-Resume`. Use the same ID and file when retrying. |

```json
{
  "target_roles": ["Software Engineer"],
  "experience": "Fresher / first job",
  "arrangements": ["Remote", "Hybrid"],
  "remote_country": "India",
  "cities": ["Pune"],
  "open_to_relocation": false
}
```

Both upload paths accept up to 5,242,880 bytes. The API validates the format, writes a private object, checks its stored length, then commits the active reference in PostgreSQL. A stale replacement returns 409 and the candidate can refresh. If a replacement fails, the previous file remains current.

Run `uv run --locked python -m src.modules.user.cleanup` hourly from `apps/api` with the API's configuration. It deletes non-current uploads created over one hour ago. Unfinished writes also get a one-hour grace period after their five-minute claim expires. Failed deletions retain their rows for the next run while the cleaner continues with other eligible uploads. The command reports removal and failure counts and exits nonzero on failure.

## Candidate consent API

Use the existing authenticated `users` Gateway service. `GET /profile/consent`
returns a policy entry for `terms`, `privacy`, and `ai`. Each entry has the
current `version`, the current user's `granted` choice, and `recorded_at`.
An unconfigured policy or a policy without a current choice returns null fields
where applicable.

`PUT /profile/consent` accepts `kind`, `version`, and `granted`. The authenticated
user supplies no account or profile ID. Repeat requests with the same choice
return the existing event. A stale version returns 409 so the UI can load the
current policy again. Keep the API and worker AI version the same. AI processing
checks the latest choice against the configured version. Do not configure a
version until the UI can present the corresponding immutable policy text.

Verified Clerk deletions continue to disable account access and now create a
pending account erasure request in the same transaction as the webhook receipt.
The request records the need for cleanup. It does not indicate completion or
start destructive work.

Candidate AI consumers tie each request to the consent event that authorized it.
They recheck that event before accepting a provider result. A withdrawal
followed by a fresh grant cannot reauthorize the earlier result.

Run `python -m src.modules.user.erasure` from `apps/api` after applying the
erasure progress migration in an approved test database. The command reports
only aggregate counts for queued, overdue, failed, and retention-expired
records. It does not schedule or execute cleanup.

## Live acceptance

Apply migration `0022` and the receipt-table grants on the intended development database. Check Core and Gateway readiness. In Clerk Dashboard, select the existing application and its development instance, then configure the Gateway HTTPS URL ending in `/webhooks/clerk` for `user.created`, `user.updated`, and `user.deleted`. Store the endpoint signing secret only in Gateway. A development tunnel should forward to Gateway port 4000.

Run the operator preview from `apps/api` with the existing instance's `CLERK_SECRET_KEY` and intended `DATABASE_URL` in the operator environment:

```sh
uv run --locked python -m src.modules.user.reconcile_clerk
```

The preview opens read-only transactions and prints aggregate counts. Each run reads at most 10 pages of 100 users by default. Increase `--max-pages` if needed. After reviewing the preview and obtaining approval for the target, rerun with `--apply-to HOST/DATABASE` using the exact target printed by the preview. Each page commits independently. Rerunning after an interruption safely starts again. The command keeps local tombstones and skips stale snapshots. Missing Clerk users never imply deletion. Reconciliation updates Clerk-owned fields and produces no synthetic delivery receipts.

For live verification, create and update a disposable account, replay a delivery, then delete that account. Check the delivery responses and receipt outcomes, verify its local data remains linked, and verify candidate access is denied. Enable delivery before the backfill so subsequent changes reach Gateway.

Sign up with a fresh development account and verify it opens setup. Sign out and log in directly to verify the dashboard opens even before setup is complete. Save preferences, interrupt an upload, and check the form retains the file. With the resume worker paused, upload a text PDF or DOCX and verify the dashboard shows Pending. Start the [worker and Beat](../../../../workers/README.md) and verify the status changes to Parsed. Replace the résumé and confirm an invalid replacement preserves the active file. Sign out and visit the dashboard to verify it requires authentication. In Clerk's delivery history, replay a supported event and confirm the profile remains intact.
