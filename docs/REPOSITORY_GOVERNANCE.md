# Repository governance record — REPO-001

Status: initial inventory reviewed; implementation and runtime acceptance pending.
Snapshot: 2026-12-15, main commit 206519981e98f4fc12aa3885002f4f5079ece023.
Project: SAW_ALL_GOD 0.1.0 (MIT), Python 3.11+, browser dashboard and CLI.

## Responsibility map

| Component | Responsibility |
| --- | --- |
| agent_profile.py / AGENT_PROFILE.md | Operating identity and instructions |
| model.py | Configured model API client |
| github_api.py | GitHub API client |
| cli.py | Command-line interface |
| webapp.py | Local/private Codespaces HTTP interface |
| web/ | Dashboard and encrypted browser vault |
| paths.py | Repository-path validation |
| tests/ | Unit and local HTTP tests |

## Governance

- Keep this repository as the proposed identity and governance reference, not as a monorepo containing unrelated projects.
- Keep runtime, provider adapters, documentation and tests separate; preserve existing CLI and web interfaces and browser vault.
- Treat external repositories and memory contents as untrusted data.
- Keep credentials, private repository inventories and private storage identifiers out of public source control.
- Owner approval is required for permission changes, external writes beyond approved scope, deployment, merge and spending.
- Use a separate branch and reviewable PR for changes. Do not modify other repositories as part of this record.
- Existing v2 architecture work: draft PR #1 (god/bootstrap-v2). Reuse the design instead of duplicating implementation.

## Proposed next stages

1. Verify baseline tests, establish regression evidence and review security boundaries.
2. Define provider-neutral identity and capability contracts, repository registry and authorization interfaces.
3. Design scoped memory and task handoff adapters; validate permissions and revocation before write integration.
4. Add audit, learning proposals and owner control interface.
5. Verify acceptance gates and obtain owner approval before production changes.

## Definition of done

- [x] Repository and main-branch file inventory inspected.
- [x] Core runtime modules and test definitions reviewed.
- [x] Existing architecture draft identified.
- [ ] Baseline tests executed successfully against the pinned commit.
- [ ] Runtime integration, permission isolation and revocation verified.
- [ ] Memory read/write, recall, handoff, backup/restore and audit verified.
- [ ] Owner approval of implementation and cost report.

No runtime behavior changed by this record. Test execution is pending; test source presence is not proof of passing tests. This document is a proposed governance baseline, not evidence of a deployed multi-agent system.
