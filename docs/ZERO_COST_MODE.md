# GOD — Zero Additional Cost Mode

Date: 2026-12-15. Status: setup runbook, not a deployed service.
Owner objective: avoid new subscription, inference API and infrastructure charges. Existing hardware, electricity, internet and existing subscriptions are not free resources. Do not create accounts to circumvent quotas, bypass provider controls, or use unapproved billing. No paid fallback. If the free allowance cannot be confirmed, stop that operation and present a local or manual alternative.

## Start from a phone

Use the existing ChatGPT account at https://chatgpt.com/ within its available features and quota. If Drive/GitHub connectors are available and authorized, provide the private return map via the owner's account. Otherwise use a sanitized owner-provided handoff. Do not copy secrets, private memory locators or credentials into public repositories. This does not transfer a ChatGPT session to another provider.

## Local inference on an existing computer

Install Python 3.11+ and Ollama from https://ollama.com/download on an existing owner-controlled computer. Choose a locally downloadable model whose license and hardware requirements fit the task. Configure the Ollama process with OLLAMA_NO_CLOUD=1 and keep its listener on loopback. Download the selected local model once; bandwidth/storage are required. Confirm it appears in ollama list. For example, a small local model can be selected if memory is limited. Avoid cloud-only model tags. Verify a local prompt before using private data.

From the cloned repository, install the existing app:
```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install -e .
saw-web
```
On Windows PowerShell, activate with .venv\Scripts\Activate.ps1 instead. In the local dashboard set the model base URL to http://127.0.0.1:11434/v1, the model name to the exact installed local tag, and the API key field to the placeholder ollama (the local endpoint ignores it). Use the encrypted browser vault; never enter actual credentials into a public issue. The existing dashboard requires approved GitHub credentials for repository operations. No OpenAI API key is required for the Ollama path. Do not configure a paid provider or automatic fallback. The app is a coding-assistant MVP, not an offline general-purpose chat or cloud-memory integration.

An optional alternative UI is Open WebUI with local Ollama, subject to its license and local setup. Keep all endpoints private, authenticate remote users, and never expose unauthenticated Ollama or the browser vault to the Internet.

## Automation and memory

- n8n Community Edition can be self-hosted on existing hardware for permitted use. Existing n8n Cloud is not assumed free. Do not launch a trial or a new paid host. Test manually before enabling scheduled workflows.
- SQLite can provide local runtime state when the proposed runtime PR is reviewed and integrated. It is not an encrypted vault or a verified copy of central memory. Keep it private and do not store credentials.
- Use existing authorized Google Drive memory on the Standard tier within published quotas. On HTTP 429, honor provider limits, use bounded backoff, and report unavailable memory. Do not use another account to evade restrictions. A backup must be explicit, encrypted where appropriate, owner-controlled, and tested.
- Supabase Free is optional only after confirming the actual organization plan, remaining quota and resource limits. Free projects can pause; do not generate artificial traffic to prevent pausing. Existing production is not a free sandbox.
- GitHub Codespaces is optional for mobile access only within confirmed included quota and with billing blocked at exhaustion. Stop when done; storage can still consume included quota. Do not create one automatically. Use private port forwarding and the existing access-token guard.
- OpenAI API billing is separate from ChatGPT; no paid inference calls are part of this mode.

## Acceptance

Verify separately: local model response with cloud disabled; no paid fallback configured; owner-approved memory read; exact GitHub scope; local automation smoke test; quota exhaustion fails closed; remote authentication; actual cost/usage review. Do not claim deployment or always-on availability until these tests are executed on the intended host. Current runbook does not enforce a provider billing cap; the owner must confirm billing controls in each provider.

Official references:
- https://github.com/ollama/ollama/blob/main/docs/api/openai-compatibility.mdx
- https://github.com/ollama/ollama/blob/main/docs/faq.mdx
- https://docs.openwebui.com/getting-started/
- https://support.n8n.io/article/can-i-get-n-8-n-for-free
- https://docs.github.com/en/billing/concepts/product-billing/github-codespaces
- https://supabase.com/pricing
- https://developers.google.com/workspace/drive/api/guides/quotas
- https://help.openai.com/en/articles/9039756-managing-billing-for-chatgpt-and-the-api-platform
