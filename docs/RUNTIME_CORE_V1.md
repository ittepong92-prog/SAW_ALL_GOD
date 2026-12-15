# GOD runtime core v1 (development prototype)

This stacked change depends on the scoped Tool Router v1 (PR #4). It introduces a trusted-host Python library, not a deployed autonomous agent.

| Module | Implemented in this branch | Remaining gate |
| --- | --- | --- |
| Tool Gateway | Exact-scope routing and a GitHubClient metadata adapter | CLI/web binding and live adapter tests |
| Security | SQLite stop/revoke controls, before/after audit receipts | Authenticated owner UI, provider revocation, concurrency/race review and tamper resistance |
| Memory | Local scoped key/value records with provenance and version | Drive/Supabase adapters, tenant authentication, encryption and retention |
| Worker | Atomic queue claim, idempotency key, bounded run_once and durable outcomes | Scheduler, crash recovery with reconciliation, cloud worker deployment |
| Intelligence | Verified-option selection by task and estimated budget | Live model catalogue and evaluations, hard metering |
| Learning | Outcome counts only | Reviewed lessons and reproducible improvement proposals |

Trust boundary: only trusted host code may configure the router, open the database or call control and memory methods. Do not give an untrusted model Python execution or database access. SQLite scope keys are namespacing, not tenant authorization. Store the database in a private owner-controlled location; it is not an encrypted vault. Adapter output is untrusted and is not automatically stored in memory. Audit entries omit resource and result bodies and exception details. Stop and revoke apply to subsequent gateway checks, not in-flight calls; concurrent revocation between check and dispatch is not covered. A process interruption leaves a running job for owner reconciliation rather than automatic replay. No cloud credentials, private resource IDs or provider secrets are embedded.

Local TDD evidence: initial missing-module failure, followed by 10 new tests and 9 existing Tool Router tests passing in Python 3.13 using a temporary SQLite database and synthetic adapters. This is not a full repository regression or live provider test. No API billing, deployment or change to platform permissions. The application still requires owner-approved provider credentials and host integration. No merge or production promotion is implied.
