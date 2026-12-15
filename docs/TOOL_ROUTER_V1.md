# GOD Tool Router v1

A provider-neutral, read-only dispatch primitive for a trusted host. The owner approves resource scopes and adapter bindings. ChatGPT can analyze the task and propose an operation; the host selects a verified adapter with an exact scope, using explicit priority. Missing scope, missing adapter, unverified capability, stop or revocation denies dispatch. Adapter failure is not retried automatically.

The module is not yet wired into CLI or webapp. No ChatGPT connector credentials, API scopes, production permissions or platform rules are changed by this code. The host must supply independently verified capability records and trusted adapter functions; model output or external data must never become an authorization record. Downstream providers must enforce their own permissions. No write operations are supported. Stop/revocation applies only to later calls in this single-process instance; it is not persistent, concurrent cancellation or provider-side token revocation.

Example with an offline test adapter:

```python
from saw_all_god.tool_router import Capability, Request, ToolRouter
router = ToolRouter(
    [Capability("example", "repo.read", "owner/repo", verified=True)],
    {"example": lambda request: {"resource": request.resource}},
)
print(router.execute(Request("repo.read", "owner/repo")))
router.stop()
```

ChatGPT integration path:
1. Use ChatGPT for intent extraction, task planning, search and authorized connector calls in the active session.
2. Keep provider tokens in approved secret stores, never in prompts, memory or public GitHub.
3. Register each new adapter only after actual scope and capability verification.
4. Integrate host-owned router with GitHub, memory and research read paths, then test end-to-end in a sandbox.
5. Design write-specific approval, audit receipts, persistent revocation, budget and stop controls separately before supporting state-changing actions.

Local evidence: focused tests were written before implementation; initial run failed on missing module (RED), then nine tests passed (GREEN) using synthetic adapters and Python standard library. Full repository suite and live integration remain pending. No paid request or deployment was performed.
