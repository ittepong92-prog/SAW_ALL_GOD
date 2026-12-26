# Team Desk — owner workspace, v0.1
A small, additive extension to SAW_ALL_GOD. It is inspired by agent orchestration patterns, not a copy or installation of OpenBot, NOCA, Replica, Claude Duet or Graphify. The current implementation is an owner-local workspace; it does not run independently billed agents.

## Use
Run the existing `saw-web` dashboard in the repository checkout (or private Codespaces with the existing access token). Unlock the existing encrypted key vault, open **บ้านของทีม AI**, and choose **ดูภาพรวมทีม**.

- **Research:** query the repository source. The host reads only regular blobs in a single exact local Git commit, selects up to five short excerpts and stores source paths, SHA-256, line and commit. No matches or unavailable checkout becomes blocked, not a success. This is lexical retrieval (RAG context preparation), not semantic embeddings or a model-generated answer.
- **Development:** record a target file and goal; the router assigns a role by folder. A structured handoff contains acceptance criteria and a recipient. The status is awaiting_client until a trusted execution client is connected. It is not a claim that code was written.
- **Ideas:** save a source URL and category (audio/image/video/code/knowledge/automation/other), with evaluation checklist: source/license, I/O contract, permissions/cost, tests and any necessary approval. Ideas are not executable registrations.
- **Board:** owner comments and persisted status, with real timestamps. The role directory is descriptive; actual agent attribution must come from authenticated identity, not an arbitrary form field.
- **Observer:** idempotent research run, one attempt, no automatic retry, no model API. A terminal result is stored with evidence. No result may be inferred from a role profile.

All data is SQLite in the host's private `~/.god-private/team.sqlite`; keep it out of Git and back it up through owner-controlled procedures. The existing web access checks, encrypted key settings, model ledger and PR review rules remain unchanged. There is no additional key requirement, external provider, background service or permission grant.

## Interface for a future NEXUS connector
Same-origin authenticated `POST /api/team` with explicitly selected action:
- `{ "action": "overview" }`: summaries, roles, proposed capabilities, owner comments.
- `{ "action": "research", "goal": "memory" }`: deterministic source lookup and artifact, saved atomically.
- `{ "action": "development", "goal": "fix X", "path": "src/saw_all_god/x.py" }`: awaiting-client work order, not authorization.
- `{ "action": "get", "id": "<task-id>" }`: retrieve the exact persisted task/result.
- `{ "action": "idea", "title": "Voice tool", "source": "https://example.com", "category": "audio" }`: proposed registry entry.
- `{ "action": "comment", "text": "Update" }`: owner-authored board comment.

Requests reject unknown fields and never execute free-form shell, fetching a submitted URL, assigning arbitrary agent names, changing repository permissions or spending API credits. Retrieved source is untrusted data. No external endpoint or cross-platform sync is connected yet; add a scoped authenticated trusted client only after testing its identity, capabilities and permissions.

## Roadmap; not implemented
- Trusted runner claims, leases and delivery receipts; acceptance gates that validate actual test artifacts before completing development.
- Agent identities, per-folder collaboration, Observer telemetry and no-progress state transitions for model work. Use a deterministic single-step path for simple requests; route complex work to small specialist team, escalate model only when necessary and budgeted.
- Optional graph evidence/semantic RAG, plus versioned capability schemas, independent tests and modular adapters for media. Do not distribute tool credentials or unverified instructions.
- NEXUS Site integration and unified task identity. Keep the source in GitHub and private runtime data in the authorized backend; do not publish API keys or private comments using GitHub Pages.

## References
- OpenAI Agents SDK orchestration: https://openai.github.io/openai-agents-python/multi_agent/
- Anthropic, Building effective agents: https://www.anthropic.com/research/building-effective-agents
- OpenBot: https://github.com/CopilotKit/OpenBot
- Graphify: https://github.com/Graphify-Labs/graphify
