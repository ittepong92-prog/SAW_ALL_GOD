# GitHub Twin — bounded source evidence runner

The NEXUS Twin controls the private queue and verification status. The GitHub
Twin runs independent, explicit, read-only tasks on GitHub-hosted runners.
This implementation is deterministic Python, not a Copilot or model call.
It does not assert that Copilot is installed, enabled, or free.

## Run contract

After the owner reviews and installs **GOD Source Evidence** on the default
branch `main`, run it through Actions > Run workflow, or an authorized
workflow_dispatch client. The workflow only runs on this public repository's
`main`; it runs the trusted dispatch commit's code, not target commit code.
Provide a JSON array containing one to four independent records:

```json
[
  {"work_id":"public-correlation-1","commit":"<40 lowercase hex>","path":"docs/TEAM_DESK.md","line":8,"blob_sha":"<40 lowercase hex>"},
  {"work_id":"public-correlation-2","commit":"<40 lowercase hex>","path":"README.md","line":1,"blob_sha":"<40 lowercase hex>"}
]
```

Resolve both SHAs from GitHub's authorized connector first. The work_id is a
random public-safe, nonpersonal correlation ID, not a NEXUS project ID or
credential. Keep the mapping to the private NEXUS task entirely on the
private side. Never include prompts, private source, personal information,
tokens or secrets as inputs; public repository run metadata and artifacts must
be treated as public. Inputs are strictly typed, allowed source paths bounded,
no arbitrary commands or URL inputs accepted, and every job runs read-only
with a per-work_id concurrency group and isolated runner. A repeated queued
job may be replaced by GitHub's concurrency policy; the coordinator must
reconcile real run status instead of treating submission as completion.

The worker fetches the exact pinned commit from the fixed public origin, does
not check out or execute target content, checks a regular Git blob, hashes
exact bytes (both Git blob SHA-1 and SHA-256), clips a single line to 500
characters, rejects oversized, binary and obvious sensitive source, and saves
a JSON receipt. No raw source is uploaded or printed. Job success is
conditional on successful artifact upload.

Receipt artifact: `source-receipt-<work_id>-<run_attempt>`, containing one
`receipt.json` with exact repository, commit, path, line, blob_sha, SHA-256,
bounded excerpt, work_id, GitHub run ID/attempt and workflow commit. Validate
run metadata (repository, workflow identity, successful conclusion), artifact
identity and expiry independently via the authorized GitHub connector; verify
the pinned public source bytes independently before claiming NEXUS success.
A JSON receipt alone cannot prove execution identity. Failure, missing artifact
or ambiguous run records leave the work pending/blocked, not complete.

No NEXUS credential is present; the WARIS coordinator initially transports and
verifies receipts using the existing authenticated public GitHub connector and
private NEXUS MCP. Direct GitHub-to-Site authentication is not established.

## Limits and permissions

- 4 parallel independent jobs per dispatch; no writes, merge, GitHub secret
  access, model calls, autonomous source execution, or workflow chaining.
- Pinned checkout and artifact upload actions; no target checkout, persisted
  Git credential, cache, third-party code evaluation, or arbitrary shell.
- New workflow must be reviewed and on main before dispatch. Existing CI/risk
  merge policies remain untouched. No approval or merge is implied by local QA.
- Standard GitHub-hosted runner availability and billing are governed by the
  account's GitHub configuration; no model API calls are made.
