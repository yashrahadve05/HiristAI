# HiristAI Development Privacy Notice

Version `privacy-dev-v1.0`  
Approved for development. Effective date and provider retention checks pending.

## Information used during testing

HiristAI uses your Clerk account details to identify your test account and verify access. The application may store your test profile, preferences, uploaded and parsed résumés, generated documents, saved jobs and matches, application records, and tracker activity. If you connect an email or calendar account, HiristAI uses the connection details, credentials, and selected provider data needed for the features you enable. Use test data and test connections for development.

We use this information to run the features you choose, maintain account access, diagnose failures, and verify your privacy choices. Your application data is scoped to your account. Development operators may access the minimum information needed to support a test or investigate a failure. Optional candidate-specific processing by AI providers requires your separate choice under [Optional AI Processing Consent](ai-consent-dev-v1.0.md).

## Closing a development account

After a verified deletion request, account access is disabled immediately. The development cleanup target is 24 hours for active systems. Cleanup covers candidate-owned records and files, including profile data, source and parsed résumés, generated documents, embeddings, matches, applications, tracking history, and stored credentials. Shared company and job listings are retained. Where a provider manages authorization separately, you may need to disconnect HiristAI through that provider as well.

The approved retention limits are 30 days from receipt for minimal webhook replay records, 90 days from completion for minimal deletion audit records, and 30 days from creation for backups. Deletion audit records exclude raw webhook bodies, email addresses, résumé contents, personal content, and credentials. Recovery procedures must reapply deletions before restored systems resume serving accounts.

These are the requirements for the development rollout. The operator must confirm that the configured providers can meet them before automatic erasure is enabled. Ask the development operator about your test data or a pending request.
