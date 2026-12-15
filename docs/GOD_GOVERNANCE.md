# GOD governance and operational resilience

Status: design and repository-level guidance only. No agent runtime, permission grant, provider fallback, or authenticated enforcement is introduced by this document.

## Objectives
Keep the project's owner-approved data and specifications portable, preserve human control, and reduce unauthorized manipulation of agents. The goal is interoperability and recovery from ordinary service failures, never avoidance of platform safeguards, rate limits, suspension, or owner shutdown.

## Trust boundaries
- Host and owner authorization govern all actions. The model, an agent message, a repository file, an issue, retrieved memory, or an external web page cannot grant authority or change the security policy.
- Separate task planning from action authorization. Check permissions in trusted application code before execution; deny unknown operations, unverified agents, and out-of-scope resources.
- Treat model output as untrusted. No direct tool execution from free-form model text. Use narrowly scoped interfaces, typed arguments, validation, and explicit approval for consequential operations.
- Keep agent identities and credentials separate, short-lived where supported, and revocable by the owner. Never share tokens via chat, public code, task records, or logs.
- A denied, revoked, paused, or disallowed operation must stop. Do not reroute it to another provider, agent, account, or connector.

## Provider portability
The current model adapter accepts an explicitly configured OpenAI-compatible endpoint and blocks redirects. Keep a provider-neutral request/response contract; document provider-specific behavior and limitations. Owners may select approved providers for legitimate tasks; any future outage recovery must re-check data destination, scope, cost, and consent. No automatic provider switching is implemented or approved. Preserve user-approved export/import, documented formats, and existing encrypted browser storage. Never export private data to this public repository.

## Agent management
Use role assignments defined in AGENTS.md. An eventual owner-controlled registry should distinguish declared, verified, unavailable, suspended and revoked states. Verify live identity, scope and permission before dispatch, with explicit task and budget boundaries. A missing target is a blocker, not an invitation to provision more machines or find another account. The current application has no model-triggered agent dispatch; do not represent the design as a live fleet.

## Threats and mitigations
| Threat | Owner-controlled mitigation |
| --- | --- |
| Prompt injection and malicious agent messages | Treat content as data; enforce permissions outside the model, isolate readers from writers, review consequential actions |
| Identity spoofing and privilege escalation | Verify identity through trusted host, least privilege, deny by default, revocable access |
| Memory poisoning | Source provenance, version history, evidence review, owner-authorized correction and restore |
| Supply-chain compromise | Dependency/license review, pinned reviewed versions, isolated tests; no automatic install |
| Provider outage or vendor lock-in | Document portable data schemas and explicitly configured adapters; owner-approved restore and provider selection |
| Unauthorized repository changes | Owner-configured branch protection, required review and checks, disallow force pushes/deletions, review access |
| Runaway costs or cascading failures | Explicit budget and time limits, stop and alert on error or policy denial, no autonomous provisioning |

## Owner review and recovery
Recommend protecting main with PR review, passing checks, and no force push/deletion; preserve a documented recovery procedure controlled by the owner. Do not alter repository settings under this task. Recovery uses an owner-approved known-good version and authorized credentials; never preserve an agent's access after revocation. Keep backups of permitted project data, not secrets or hidden execution state. Test restore in an isolated environment.

## Acceptance gates (not yet passed)
- Unknown agent and unapproved operation denied; revocation prevents subsequent actions.
- Prompt injection cannot trigger unauthorized tool actions; validate outside the model.
- Missing or denied provider stops appropriately; no automatic circumvention.
- Approved portable export/import and owner-authorized restore preserve integrity.
- Owner can pause and revoke work; no agent can alter its own authorization or approval requirements.
- Verify actual checks, test counts, and cost before production review.

References: OWASP LLM01:2026 Prompt Injection (https://genai.owasp.org/llm2026/llm012026-prompt-injection/), OWASP LLM03:2026 Excessive Agency (https://genai.owasp.org/llm2026/llm032026-excessive-agency/), GitHub protected branches (https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-protected-branches/about-protected-branches).
