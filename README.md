# SAW_ALL_GOD

An open-source, user-controlled GitHub coding-agent foundation. It can inspect repositories, ask a configured OpenAI-compatible model about one selected file, and submit an explicitly approved single-file change as a pull request. It does not merge PRs, run repository code, or push changes to the default branch.

> This is an MVP foundation, not a feature-complete Copilot replacement. Review every model response and pull request. Repository contents sent to a model are disclosed to the endpoint you configure.

## Requirements

- Python 3.11+
- A GitHub Fine-grained Personal Access Token limited to the repositories you intend to use. For production, prefer a GitHub App installed only on selected repositories with **Contents: read/write** and **Pull requests: read/write** permissions.
- Optional: an OpenAI-compatible chat-completions endpoint for model questions.

Never commit tokens or model API keys. The web dashboard encrypts credentials and local question history in the browser with AES-GCM; a passphrase-derived key is not sent to the server. If you forget the passphrase, the encrypted vault cannot be recovered. Anyone with access to your unlocked browser profile can use its secrets.

## Universal Adaptive Intelligence profile

The agent's model instructions now follow the eight principles in [AGENT_PROFILE.md](AGENT_PROFILE.md): understand intent, reason transparently, use only authorized context and tools, be clear about memory and task scope, report activity honestly, and wait for approval before writes. The profile does not grant capabilities the app does not have; current limitations are documented there.

ChatGPT Plus cannot be used as an API/plugin credential by this app. To call an OpenAI model, configure an OpenAI API key separately; API usage is billed separately from ChatGPT Plus. The profile may be copied into a Custom GPT's instructions, but that alone does not grant repository access.

## Install

```bash
python -m venv .venv
. .venv/bin/activate
pip install -e .
```

## Local web dashboard

Start the server and open the printed localhost URL:

```bash
saw-web
```

The server binds only to `127.0.0.1`, not your network. Easy Mode opens a free read-only search of the public SAW_ALL_GOD repository without a vault, GitHub token or model API key. This is repository discovery, not generative AI. Choose **ตั้งค่า AI เพิ่มเติม / GitHub** only when you need AI or privileged operations. Set or unlock the vault and save provider keys once using **บันทึกคีย์แบบเข้ารหัส**. Existing saved keys are restored on unlock; the vault stays unlocked in the current page until locked or reloaded. The next page load requires the existing vault passphrase for privileged operations, not the provider keys again. Public search remains available without unlocking. Click **อนุมัติและเชื่อมต่อ GitHub** only when you need the PAT to list accessible repositories. The browser stores encrypted settings and question history; the server does not persist credentials. No vault passphrase or decryption key is persisted to restore privileged sessions automatically. Cloud model usage still requires a provider API key and explicit approval.

### Keyless local AI

With Ollama already running on this trusted computer and `qwen3:4b` installed, start `saw-web --local-ai`. The first screen is a real chat with the installed model, not public repository search. No Vault or API key is required for this local conversation. Only the fixed loopback endpoint is used; remote mode is disallowed, conversation context stays in the tab, and no model tools, automatic repository writes, or external API calls are enabled. Public repository search and the existing encrypted cloud AI setup remain separate. Closing/reloading the tab clears the local conversation. Use only on a trusted computer. The owner stop flag blocks new local AI requests.

## Use from a phone with GitHub Codespaces

The default local server is intentionally unavailable to other devices. To use the dashboard on a phone, create a **private** Codespace for this repository. The included devcontainer forwards port `8765` privately. In Codespaces settings, add a repository or Codespace secret named `SAW_WEB_ACCESS_TOKEN` with a randomly generated value of at least 32 characters; for example, generate one with `openssl rand -hex 32` in a trusted terminal. Then, in the Codespace terminal, run:

```bash
saw-web --remote
```

Open the forwarded port URL from Codespaces on your phone, enter the remote access token, then unlock the browser-encrypted vault. Keep the port visibility **Private**. The app binds to the Codespace network only in `--remote` mode, accepts forwarded `*.app.github.dev` hosts, and requires the extra access token for every API operation. The remote token is kept in the current browser tab's session storage; log out when finished. Do not expose this port publicly or paste either token into chat/issues.

Codespaces availability and usage limits depend on your GitHub plan. This setup does not grant the app permissions by itself: you still provide a restricted GitHub PAT and explicitly approve each connection or PR action.

The dashboard can:

- Read one selected repository file and send that file plus your question to your configured model endpoint.
- Prepare a change by taking the full desired file contents and, only after an explicit confirmation, create a branch and open a Pull Request.
- Save question/answer history inside the encrypted browser vault.

The model does not have direct GitHub write tools. Inspect the proposed file and review GitHub checks before merging a PR. The app does not execute shell commands or automatically merge changes.

> Use only on a trusted device. The GitHub PAT is sent to GitHub API; the model API key and selected source file are sent to the model endpoint only when you confirm a model request. Do not use a shared browser profile or send sensitive files to third-party model providers.

## CLI commands

List repositories visible to `GITHUB_TOKEN`:

```bash
export GITHUB_TOKEN="<token>"
saw repos
```

Inspect metadata or read a file:

```bash
saw inspect ittepong92-prog/SAW_ALL_GOD
saw inspect ittepong92-prog/SAW_ALL_GOD --path README.md
```

Ask a configured model about one selected file (up to 50,000 characters):

```bash
export SAW_MODEL_BASE_URL="https://api.example.com/v1"
export SAW_MODEL_API_KEY="<model-key>"
export SAW_MODEL_NAME="your-model"
saw ask ittepong92-prog/SAW_ALL_GOD --path README.md --question "Summarize this project"
```

Propose a one-file change from a local file and open a PR. Without `--confirm`, no GitHub write is performed:

```bash
saw propose ittepong92-prog/SAW_ALL_GOD \
  --path docs/overview.md --source ./overview.md \
  --title "Add project overview" --confirm
```

## Development

```bash
python -m unittest discover -s tests -v
```

## License

MIT. See [LICENSE](LICENSE).

### Team Desk (initial local workspace)
An optional compact team workspace for bounded repository-source research,
development work orders, tool ideas and owner comments. It preserves the existing
key vault and permission controls; no paid model calls are made by this module.
See [Team Desk](docs/TEAM_DESK.md) for the interface, actual behavior and limitations.
