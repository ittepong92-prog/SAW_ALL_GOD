# GOD v2 bootstrap design

This is a proposed architecture, not a deployed runtime. The existing Python package, UI and browser vault are preserved. No private memory locators, credentials or production settings belong in this public repository.

## Boundaries

```mermaid
flowchart TD
 A[Authorized host adapter] --> G[Authentication and security gate]
 G --> I[Identity and capability registry]
 G --> M[Memory adapter interface]
 G --> T[Task handoff engine]
 T --> L[Learning proposals]
 I --> U[Owner control center]
 M --> D[Owner-configured private storage]
 G --> Q[Audit events]
```

Use environment-specific configuration; deny by default. Treat memory content as untrusted. Verify descendant scope for every storage operation. An agent cannot grant its own permissions. Separate observed capabilities from declared capabilities. No automatic production merge, deployment or cost commitments.

## Implementation order

1. Inspect existing agent_profile, model, cli, webapp and tests. Preserve current behavior and AES-GCM browser vault.
2. Define provider-neutral identity, capability, authentication and memory interfaces; implement least-privilege authorization and revocation first.
3. Add typed record metadata (source, timestamp, version, confidence), guarded updates and archive/restore with owner authorization; never embed private storage IDs or tokens.
4. Add task handoff, audit and learning proposal workflows; owner dashboard with responsive layout and evidence-based states.
5. Run unit and full regression tests, sandbox integration and cross-platform acceptance tests before owner review.

## Acceptance gates

Identity consistency, agent authentication, memory read/write, cross-session recall, cross-platform handoff, permission isolation and revocation, backup/restore, security regression, dashboard runtime and cost report. No gate is considered passed solely because this design exists.
