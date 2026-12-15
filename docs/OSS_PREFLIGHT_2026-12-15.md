# OSS Dependency Preflight — 2026-12-15 (ICT)
Status: PARTIAL / INSTALLATION HOLD. Owner authorized investigation, compatibility tests and isolated installation only after gates pass. No PR, merge, deploy, permission changes, or production access.

## Baseline
- SAW_ALL_GOD main commit b40841c0555633e38becffb6f68d875e983d4e9e; protected, public; Python >=3.11, MIT, zero runtime dependencies.
- Read README, AGENT_PROFILE, pyproject, recursive tree, both CI workflows and risk-merge policy. AGENTS.md absent (404).
- Preserve AES-GCM vault, explicit write approval, no arbitrary shell execution, no external disclosure of repository contents or credentials. GOD_MEMORY_CORE remains authoritative; no persistent memory operation performed.
- GitHub connector confirmed read/write access. Local sandbox Python 3.13.5, Node 22.16.0, Go available, Docker not found. git ls-remote failed: Could not resolve host github.com. No dependencies downloaded or executed. No regression/compatibility tests run.

## Upstream checkpoints
All 12 repositories confirmed public and non-archived via GitHub API. Latest release tags below are discovery references, NOT verified immutable artifact pins or installation approvals. Each upstream link is canonical.

| Repository | License | Latest release | Proposed isolated integration | Gate |
|---|---|---|---|---|
| https://github.com/a2aproject/A2A | Apache-2.0 | v1.0.1 | protocol adapter, not SDK assumption | Pending |
| https://github.com/mcpjungle/MCPJungle | MPL-2.0 | 0.4.7 | external gateway, preserve MPL-covered file notices/source obligations | License review |
| https://github.com/microsoft/playwright-mcp | Apache-2.0 | v0.0.87 | isolated browser MCP, no owner browser profile | Security review |
| https://github.com/browser-use/browser-use | MIT | 1.0.12 | optional isolated Python agent, no paid LLM or cloud | Security review |
| https://github.com/mem0ai/mem0 | Apache-2.0 | ts-v3.3.1 (not Python SDK) | optional memory adapter, synthetic data only | Security review |
| https://github.com/temporalio/temporal | MIT | v1.32.3 | external durable workflow service, no provisioning | Pending |
| https://github.com/modelcontextprotocol/registry | NOASSERTION | v1.8.33 | read-only discovery adapter | Mixed license review |
| https://github.com/agentclientprotocol/agent-client-protocol | Apache-2.0 | schema-v1.38.0 | protocol adapter | Pending |
| https://github.com/open-policy-agent/opa | Apache-2.0 | v1.23.2 | policy evaluation sidecar, fail closed | Security review |
| https://github.com/microsoft/markitdown | MIT | v0.1.10 | optional isolated document converter | Security review |
| https://github.com/gitleaks/gitleaks | MIT | v8.30.1 | CI scanning with synthetic test secrets | HOLD: latest tag affected by reported advisory |
| https://github.com/open-telemetry/opentelemetry-collector | Apache-2.0 | v0.167.0 | local metadata-only observability | Pending |

## Preliminary security evidence
- GitHub connector disallows security-advisories API endpoint (all 12 attempts rejected). Public search used instead; not exhaustive and not a transitive vulnerability scan.
- Gitleaks <=8.30.1 report file permissions: https://github.com/advisories/GHSA-w4h6-9gpx-7gm5. Latest reported release affected; hold until verified fix.
- Mem0 historical SQL injection: https://github.com/advisories/GHSA-7587-9684-52r6. Resolve correct Python release and audit dependencies before testing.
- OPA v1.23.2 release addresses security issue: https://github.com/open-policy-agent/opa/releases/tag/v1.23.2 and https://github.com/open-policy-agent/opa/security/advisories/GHSA-3286-9922-cjp3.
- Playwright MCP reported security concerns: https://github.com/microsoft/playwright-mcp/issues/1206 and https://github.com/microsoft/playwright-mcp/issues/1495. Issue reports not independently verified; isolate browser and deny unrestricted code execution.
- MarkItDown issue report: https://github.com/microsoft/markitdown/issues/1565. Untrusted files require sandboxing.
- MCP Registry LICENSE states transition MIT to Apache-2.0, documentation except specifications CC-BY-4.0; https://github.com/modelcontextprotocol/registry/blob/main/LICENSE. Inspect per-file obligations before copying.
- MCPJungle 0.4.7 release notes report Go security upgrades: https://github.com/mcpjungle/MCPJungle/releases/tag/0.4.7.

## Next gates (not executed)
1. Resolve exact release commit and artifact SHA256/signature; collect SBOM and direct/transitive license notices.
2. Scan exact dependency graph and advisories; reject unresolved high/critical risks, unverifiable artifacts or licenses.
3. Test in disposable environment without owner credentials, production data, paid APIs or network access after artifact acquisition. Use synthetic inputs and mock integrations.
4. Validate Python >=3.11 compatibility and full existing unittest regression. Verify deny-by-default policy, user confirmation, secret redaction, tool isolation and no outbound telemetry.
5. Install only passing candidates in isolated environment. Continue-on-error, checkpoint each item. Do not activate, merge, deploy or change repository permissions without explicit approval.

## Counts
12/12 repository metadata and release lookups; 10/12 preliminary permissive license screening; 2 license reviews; 0 full security passes; 0 runtime compatibility passes; 0 installations; 0 production actions.
