# HiristAI database

Core uses this Python package for PostgreSQL, Alembic and Neon Object Storage. Install dependencies with uv. The npm workspace exposes the same tasks to Turborepo.

## Configure a Neon branch

Use a development branch for setup. Set `DATABASE_URL` to the pooled TLS connection URL for the runtime role and `DATABASE_URL_UNPOOLED` to the direct TLS URL for the migration role. Both URLs should identify the same database. Set `NEON_BRANCH_ID` for usage reports. Keep the Neon management API key in the operator environment.

Set the branch's `AWS_ENDPOINT_URL_S3`, `AWS_REGION`, `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY` and `RESUME_BUCKET` in the Core environment. Use the existing private `resume` bucket after confirming its exact name and branch in Neon Console. Before changing bucket or endpoint, check every active upload key with a signed `HeadObject` on the destination. Get the keys by joining `candidate_profiles.resume_id` to `candidate_uploads.id` and using `profiles/{profile_id}/{upload_id}`. Resolve any missing keys before cutover. [Neon bucket management](https://neon.com/docs/storage/buckets) · [Storage credentials](https://neon.com/docs/storage/authentication)

From the repository root, apply migrations explicitly with the intended environment file.

```sh
uv run --project packages/database --locked --env-file apps/api/.env alembic -c packages/database/alembic.ini upgrade head
```

Apply through `0003_upload_write_claim` before starting the updated Core or workers. Create dedicated login roles outside administrative roles. Run the following as the migration owner, replacing the role names with the Core and worker login roles. Grant both CONNECT on the application database and keep CREATE privileges with the migration role.

```sql
GRANT USAGE ON SCHEMA public TO hiristai_runtime;
GRANT SELECT, INSERT, UPDATE ON public.candidate_profiles TO hiristai_runtime;
GRANT SELECT, INSERT, DELETE ON public.candidate_uploads TO hiristai_runtime;
GRANT UPDATE (write_token, write_expires_at) ON public.candidate_uploads TO hiristai_runtime;
GRANT SELECT, INSERT ON public.resume_parses TO hiristai_runtime;
GRANT SELECT, INSERT ON public.clerk_webhook_receipts TO hiristai_runtime;
GRANT SELECT, INSERT ON public.candidate_consent_events TO hiristai_runtime;
GRANT USAGE ON SEQUENCE public.candidate_consent_events_id_seq TO hiristai_runtime;
GRANT SELECT, INSERT ON public.account_erasure_requests TO hiristai_runtime;
GRANT SELECT ON public.alembic_version TO hiristai_runtime;

GRANT USAGE ON SCHEMA public TO hiristai_worker;
GRANT SELECT ON public.candidate_profiles, public.candidate_uploads TO hiristai_worker;
GRANT SELECT ON public.candidate_consent_events TO hiristai_worker;
-- Read-only aggregate retention audit, when enabled in the worker.
GRANT SELECT (requested_at, completed_at, failure_code) ON public.account_erasure_requests TO hiristai_worker;
GRANT SELECT (processed_at) ON public.clerk_webhook_receipts TO hiristai_worker;
GRANT UPDATE (resume_id) ON public.candidate_profiles TO hiristai_worker;
GRANT SELECT, UPDATE ON public.resume_parses TO hiristai_worker;
```

The worker's column grant allows it to lock the profile before claiming or
saving a parse. The worker updates only `resume_parses`.

Core exposes liveness at `/health` and checks the installed migration revision at `/ready`. Each process uses a three-connection application pool and at most one separate readiness connection.

## Clerk identity schema

Migration `0022_clerk_identity_contracts` adds nullable first/last names, primary-email verification, Clerk creation/update/event timestamps and last synchronization time to `candidate_profiles`. Existing rows keep their internal IDs, email, preferences, completion status and résumé relationships. Unknown verification remains `NULL`, including after migration. Clerk timestamps use Unix milliseconds; `last_synced_at` uses a timezone-aware PostgreSQL timestamp. The legacy `event_time` and `event_id` fields remain compatible with the existing webhook handler.

`clerk_webhook_receipts` reserves a unique delivery ID for each processed Clerk lifecycle event. It stores the Clerk user ID, event type, provider timestamps, processing outcome, optional identity hash, bounded diagnostic code and processing timestamp. It contains no raw webhook payload or credentials. Receipts have no profile foreign key so deduplication history can survive independently of profile provisioning.

The user module's transactional synchronization service now populates these identity fields and delivery receipts. It commits both together and uses the two provider clocks for ordering; conflicting equal versions are flagged for the later reconciliation workflow. The receipt table needs only `SELECT` and `INSERT` for normal runtime processing. Apply this migration before running the updated Core; `/ready` rejects an outdated schema. See the [user module guide](../../apps/api/src/modules/user/README.md#transactional-clerk-synchronization) for processing contracts and independent backend tests. Clerk deletion disables the profile while retaining its data and active résumé reference.

An application rollback should retain the additive schema. Schema downgrade to `0021_remote_feed_india` refuses to run if any new identity field is populated or any receipt exists. Export and retain synchronization history before any separately approved data-removal procedure. Empty-schema downgrade and upgrade are tested against disposable PostgreSQL, without applying changes to the configured application database.

## Maintenance

Schedule the following two commands hourly with the existing host scheduler and capture their output. Run each from the repository root with the intended runtime configuration. A failed cleanup exits nonzero and the next run retries retained rows.

```sh
uv run --directory apps/api --locked python -m src.modules.user.cleanup
uv run --project packages/database --locked --env-file apps/api/.env python -m hiristai_database.usage
```

The usage report covers the selected database and bucket. It warns at 80% and marks 90% as urgent against 1 GB PostgreSQL and 5 GB object storage. Use Neon Console for project totals. At the 5 MiB limit, 1,000 active files would occupy about 5.243 decimal GB before temporary uploads. [Neon plan limits](https://neon.com/docs/introduction/plans)

## Verification

```sh
npm run test --workspace @hiristai/database
npm run test:integration --workspace @hiristai/database
npm run test:neon --workspace @hiristai/database
```

The integration suite starts a disposable Docker PostgreSQL 18 container by default. Set `TEST_POSTGRES_IMAGE=postgres:<major>` to match the selected Neon branch's major version.

The Neon test skips until `NEON_TEST_ENABLED=1`. Supply a dedicated, migrated child branch and a private test bucket using these environment variables.

- `NEON_TEST_API_KEY`, `NEON_TEST_PROJECT_ID`, `NEON_TEST_BRANCH_ID`, `NEON_TEST_ENDPOINT_ID`
- `NEON_TEST_DATABASE_URL`, `NEON_TEST_DATABASE_URL_UNPOOLED`
- `NEON_TEST_AWS_ENDPOINT_URL_S3`, `NEON_TEST_AWS_REGION`, `NEON_TEST_AWS_ACCESS_KEY_ID`, `NEON_TEST_AWS_SECRET_ACCESS_KEY`, `NEON_TEST_RESUME_BUCKET`

The test confirms target ownership and bucket privacy using Neon's management API, rolls back synthetic database rows and deletes its own temporary object. [Neon branch API](https://neon.com/docs/reference/api/branches/get-project-branch) · [Neon bucket API](https://neon.com/docs/reference/api/buckets/list-project-branch-buckets)
