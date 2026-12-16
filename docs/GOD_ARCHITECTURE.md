# GOD integration architecture

This document is the integration map for the existing application and the
prototypes contributed by PRs #1–6 and #8. It does not imply deployment,
production readiness, or owner approval. Use the existing application before
adding another provider, paid service, or runtime.

## Boundaries and status

| Domain | Current home | Status and boundary |
| --- | --- | --- |
| Identity | `agent_profile.py`, `AGENTS.md`, `GOD_CORE_IDENTITY_SECURITY.md` | Profile and owner-governance guidance only; no authenticated agent identity registry |
| Governance | `GOD_GOVERNANCE.md`, `REPOSITORY_GOVERNANCE.md`, `work_cycle.py` | Owner-controlled policy and evidence checkpoints; repository settings and owner approval remain external |
| Memory | `memory_core.py`, `runtime_core.Store`, browser vault | Local SQLite records have exact scope, provenance, and version; no tenant auth, encryption, or cloud memory |
| Tools | `tool_router.py`, `runtime_core.Gateway` | Trusted-host, exact-scope read-only dispatch; not wired into CLI/web and not a model sandbox |
| Skills | `AGENT_PROFILE.md`, `work_cycle.py` | No executable skill registry or autonomous skill loading; role labels/checkpoints are descriptive |
| Security | `GOD_CORE_IDENTITY_SECURITY.md`, `GOD_GOVERNANCE.md`, `runtime_core.Store` | Guidance plus local stop/revoke/audit controls; no authenticated owner UI, provider revocation, tamper resistance, or concurrency guarantee |
| Runtime | `runtime_core.py` | Local library prototype; the existing CLI and web application behavior is unchanged |
| Worker | `runtime_core.Worker` | One explicit `run_once`; no scheduler, automatic retry, or deployment |
| Learning | `runtime_core.Store.learning_summary`, `work_cycle.review` | Outcome counts and review proposals only; no automatic policy, memory, or code promotion |
| Bricolage | `bricolage.py` | Static bounded read-only chains with scalar projection; no discovery, writes, retries, or live provider composition |
| Cross-platform adapters | `runtime_core.github_metadata_adapter`, `TOOL_ROUTER_V1.md` | Provider-neutral callable boundary and one GitHub metadata adapter example; no live cross-platform or cloud connector suite |

## Request path

```text
owner-approved host configuration
  -> exact-scope read-only ToolRouter
  -> Gateway (persistent local stop/revoke checks and minimal audit)
  -> explicitly supplied adapter
  -> optional static Bricolage receipt projection
```

The worker can claim one bounded local job and use the same gateway. The host,
not model output or retrieved content, constructs requests and static plans.
Every downstream provider must independently enforce its authorization. A
denial, revocation, or failure must not trigger provider switching or retries.
Existing `saw` CLI, `saw-web`, GitHub PR approval, browser-vault encryption, and
model endpoint protections are preserved; these prototypes do not activate or
bypass those existing paths.

## Free-first and release gates

The integration uses Python's standard library and adds no dependency,
credential, service, workflow, or paid call. Test fixtures use temporary local
SQLite databases and synthetic adapters. Before any owner-controlled release,
integrate the reviewed components with the host, verify authentication and
authorization at each boundary, test concurrency/revocation and platform
adapters, run cross-platform acceptance tests, and review the complete
regression evidence. Keep merge, deployment, permissions, and provider setup
under owner control.
