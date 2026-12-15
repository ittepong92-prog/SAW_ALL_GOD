# Device control P0 — proposal policy

Status: foundation only; no live provider is bundled or registered. The module never executes shell commands, controls a desktop or grants permissions.

## Architecture

Owner-approved host connection -> authenticated device snapshot -> capability and grant policy -> explicit host confirmation (for GUI diagnostics) -> future provider adapter -> execution-time target verification -> audit and result.

The host must be the source of truth for owner identity, online status, grants, expiry, revocation and per-operation confirmation. Never accept these from model-generated text or remote content. A policy result authorizes a proposal only. It is not an execution token. A future adapter must enforce fresh authorization atomically, target binding, bounded operations, cancellation and audit. No privileged execution, arbitrary shell endpoint, credential capture, unattended installation or permission changes.

## Scope and next steps

1. P0: capability registry and fail-closed proposal gate (this change); private connector integration and live health checks are pending.
2. P0: isolated GUI diagnostic, screen capture with user-authorized target/redaction and target revalidation before input. Prior local proof of concept is not packaged here; live provider implementation remains pending.
3. P1: application/browser adapters, device discovery, reconnect, cancellation and task state; each subject to owner-approved scope.
4. P2: audit persistence, learning from sanitized results, and owner control center.

Run `PYTHONPATH=src python -m unittest discover -s tests -v`. No extra dependencies required. Do not store private device identifiers, paths, credentials, screenshots or private memory references in this public repository.
