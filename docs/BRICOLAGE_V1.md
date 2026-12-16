# GOD Bricolage v1

Status: bounded read-chain library; not a deployed orchestrator. Reuse existing authorized tools for concrete owner tasks before adding providers or resources.

## Composition

The trusted host builds a static tuple of up to eight ReadStep requests, each with explicit scalar output fields, and passes Gateway.execute to run_chain. The chain combines receipts and can compare the same selected field between two results. It rejects invalid plans before dispatch and stops on denial or failure. External outputs cannot supply new tool requests. The host must explicitly select non-sensitive fields; projection is not a secret-detection mechanism. No retries, new permissions, resource acquisition, autonomous tool discovery or deployment are part of the engine.

## Recipes

- Release consistency: GitHub commit/PR metadata + approved task checkpoint -> report whether version references match.
- Readiness review: database health + repository release status -> distinguish a healthy database from deployed application readiness.
- Knowledge review: approved public documentation + current repository capability -> gap analysis for owner review.
- Cost review: existing usage evidence + published limits -> fail closed if cost is uncertain; do not trigger paid fallback.

Recipes are design examples, not installed integrations. In ChatGPT on 2026-12-15, GitHub PR #5 head matched the previously recorded private checkpoint and a synthetic recall marker was present. This manual connector composition is not proof of the Python engine calling live providers. Do not expose private memory identifiers or contents in this public repository.

## Test evidence

Initial RED: missing bricolage module. GREEN: 10 new chain tests, 10 runtime tests and 9 router tests passed locally under Python 3.13. Only the focused prototype suite was present in the sandbox, not the entire repository. No new dependencies or paid calls. This branch stacks on PR #5. Live adapter wiring, full regression, host authentication and concurrency safety remain release gates.
