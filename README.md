# SAW_ALL_GOD

An open-source, user-controlled GitHub coding-agent foundation. It can inspect repositories, ask a configured OpenAI-compatible model about one selected file, and submit an explicitly approved single-file change as a pull request. It does not merge PRs, run repository code, or push changes to the default branch.

> This is an MVP foundation, not a feature-complete Copilot replacement. Review every model response and pull request. Repository contents sent to a model are disclosed to the endpoint you configure.

## Requirements

- Python 3.11+
- A GitHub Fine-grained Personal Access Token limited to the repositories you intend to use. For production, prefer a GitHub App installed only on selected repositories with **Contents: read/write** and **Pull requests: read/write** permissions.
- Optional: an OpenAI-compatible chat-completions endpoint for model questions.

Never commit tokens or model API keys. The web dashboard encrypts credentials and question history in the browser with AES-GCM; a passphrase-derived key is not sent to the server. The server stores only this encrypted vault snapshot in a local SQLite database and can optionally mirror it to Supabase. If you forget the passphrase, the encrypted vault cannot be recovered. Anyone with access to your unlocked browser profile can use its secrets.

## Universal Adaptive Intelligence profile

The agent's model instructions now follow the eight principles in [AGENT_PROFILE.md](AGENT_PROFILE.md): understand intent, reason transparently, use only authorized context and tools, be clear about memory and task scope, report activity honestly, and wait for approval before writes. The profile does not grant capabilities the app does not have; current limitations are documented there.

ChatGPT Plus cannot be used as an API/plugin credential by this app. To call an OpenAI model, configure an OpenAI API key separately; API usage is billed separately from ChatGPT Plus. The profile may be copied into a Custom GPT's instructions, but that alone does not grant repository access.

## Install

Clone the repository and create an isolated Python environment:

```bash
git clone https://github.com/ittepong92-prog/SAW_ALL_GOD.git
cd SAW_ALL_GOD
python -m venv .venv
. .venv/bin/activate
pip install -e .
```

## Configuration

Copy [`.env.example`](.env.example) to `.env` and replace the example values with your own. `.env` is ignored by Git; never commit real tokens or API keys. The application does not load `.env` automatically. To export its values into the current shell before using the CLI:

```bash
cp .env.example .env
# Edit .env and replace the placeholders first.
set -a
. ./.env
set +a
```

`GITHUB_TOKEN` is a fine-grained PAT limited to the required repositories, with **Contents: read/write** and **Pull requests: read/write** permissions. `SAW_MODEL_BASE_URL`, `SAW_MODEL_API_KEY`, and `SAW_MODEL_NAME` are optional for model questions; use an OpenAI-compatible chat-completions endpoint. Remote Codespaces use additionally requires `SAW_WEB_ACCESS_TOKEN` with at least 32 characters. Do not reuse the example values.

The web dashboard does not read these environment variables for GitHub or model credentials: enter those in the dashboard and save them in its browser-encrypted vault. For remote Codespaces, `SAW_WEB_ACCESS_TOKEN` is read by the server process.

### Persistent memory and optional cloud backup

The browser can opt to include up to three relevant past Q&A entries from the same repository in a model request. Matching uses the repository, file path, and simple keyword overlap; it is not semantic/vector search. The confirmation dialog tells you when saved history will be sent to the configured model endpoint.

The encrypted vault is saved locally in SQLite at `~/.local/share/saw-all-god/memory.sqlite3` by default (override with `SAW_MEMORY_DB_PATH`). To add optional cloud backup:

1. Create a Supabase project. If you rely on a free plan, check the provider's current pricing, quotas, and pause/retention rules first; these can change.
2. Run [`docs/supabase-memory-schema.sql`](docs/supabase-memory-schema.sql) in the Supabase SQL Editor.
3. Set `SAW_MEMORY_CLOUD_URL` to the project URL and `SAW_MEMORY_CLOUD_KEY` to its `service_role` key in the server's environment. Keep the service key private; never put it in browser settings or a public Codespaces secret. The app contacts Supabase only from its Python server.
4. Restart `saw-web`. The dashboard reports whether the vault is backed up locally or in both SQLite and Supabase. To restore on another browser, enter the same Vault ID and passphrase. Use one device at a time: simultaneous changes use last-write-wins and can overwrite one another.

Both SQLite and Supabase receive only the AES-GCM encrypted vault record, not readable credentials or history. The encrypted record contains all vault settings as well as history. Cloud sync is disabled unless both environment variables are configured. The Vault ID is an identifier, not a secret; protect the passphrase and keep remote Codespaces access private.

## What you can do

- **Use the local web dashboard:** run `saw-web`, connect to GitHub with a fine-grained PAT, and optionally configure an OpenAI-compatible chat-completions endpoint to ask questions about a selected repository file.
- **Limit GitHub access:** create a PAT for only the repositories you need, granting **Contents: read/write** and **Pull requests: read/write**. The app uses it to read files and, when you explicitly approve, create a branch and pull request.
- **Use the CLI:** `saw repos` lists accessible repositories; `saw inspect OWNER/REPO [--path FILE]` inspects metadata or reads a file; `saw ask OWNER/REPO --path FILE --question "..."` asks the configured model about one file.
- **Propose a change:** `saw propose OWNER/REPO --path FILE --source LOCAL_FILE --title "..." --confirm` submits a one-file change as a PR. The `--confirm` flag is required to perform GitHub writes; the app never merges the PR.

## Local web dashboard

Start the server and open the printed localhost URL:

```bash
saw-web
```

The server binds only to `127.0.0.1`, not your network. In the page, set a vault passphrase, enter provider keys, and click **บันทึกคีย์แบบเข้ารหัส**. Click **อนุมัติและเชื่อมต่อ GitHub** to send the PAT to GitHub and list repositories it can access. The browser encrypts settings and question history; the server persists only the encrypted vault snapshot.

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
- Save question/answer history inside the encrypted browser vault and local SQLite; optionally back up the encrypted vault to Supabase.

The model does not have direct GitHub write tools. When enabled, relevant history is sent with the selected file and question to the model endpoint. Inspect proposed files and review GitHub checks before merging a PR. The app does not execute repository shell commands or automatically merge changes.

> Use only on a trusted device. The GitHub PAT is sent to GitHub API; the model API key and selected source file are sent to the model endpoint only when you confirm a model request. Do not use a shared browser profile or send sensitive files to third-party model providers.

## End-to-end workflow

1. Install the project using the commands above.
2. Start the dashboard with `saw-web`, open the localhost URL, and set a strong vault passphrase (at least 12 characters).
3. Enter a repository-scoped GitHub PAT. If you want model answers, also enter the model API base URL, key, and model name. Save the settings to encrypt them in the browser.
4. Choose **อนุมัติและเชื่อมต่อ GitHub**, select a repository, enter a repository-relative file path and question, and choose whether to include matching saved history. Confirm before sending the selected file, question, and (if enabled) history to the configured model endpoint.
5. To propose a change, paste the complete desired contents of one file, enter its path and a PR title, then review and confirm the branch/PR action. Inspect the resulting diff and checks on GitHub; this app does not merge PRs.

For CLI use, first export `.env` as shown above. Run `saw inspect OWNER/REPO` to check repository access, then `saw ask OWNER/REPO --path README.md --question "Summarize this project"`. To create a PR from a local file, use `saw propose OWNER/REPO --path docs/overview.md --source ./overview.md --title "Add project overview" --confirm`; without `--confirm`, the command only prints what it would do.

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

## Troubleshooting

- **GitHub returns 401:** Check that the PAT is valid, not expired or revoked, and that `GITHUB_TOKEN` is exported for CLI use. In the dashboard, re-enter and save the token in the unlocked vault.
- **GitHub returns 403 or a repository is missing:** Confirm the token's repository selection and **Contents** / **Pull requests** permissions. Organization repositories may also require organization approval or SSO authorization.
- **Model request fails:** Verify the endpoint ends with the API base path expected by your provider (for example `https://api.openai.com/v1`), uses HTTPS when remote, and has the correct model name/key. The selected file must be no larger than 50,000 characters.
- **File cannot be read:** Use a repository-relative path such as `src/app.py`; check spelling, capitalization, and that the file exists on the default branch. The Contents API cannot return every oversized file.
- **The server cannot start:** Check whether the port is already in use; choose another allowed port with `saw-web --port 8766`.
- **Codespaces page or API is unavailable:** Use a private Codespace and keep the forwarded port visibility **Private**. Confirm `SAW_WEB_ACCESS_TOKEN` is set in the server environment and is at least 32 characters, then restart `saw-web --remote`.
- **Vault will not unlock:** Make sure you are using the original passphrase and the same browser profile. The vault is stored in that browser's local storage and cannot be recovered if its passphrase is lost or its data is deleted.

## Roadmap

The following are possible future improvements, not features currently available or committed to a release:

- Multi-file change proposals with a reviewable diff before approval.
- More repository browsing and search, while keeping access scoped and user-controlled.
- Optional GitHub App authentication and clearer permission checks.
- Semantic memory retrieval and conflict-aware multi-device history merging.
- Per-user cloud identity and access controls before supporting shared or multi-user deployments.
- Additional tests, accessibility improvements, and localization.

Feature requests and bug reports are welcome through [GitHub Issues](https://github.com/ittepong92-prog/SAW_ALL_GOD/issues). Include reproducible steps and relevant error messages, but **never include PATs, API keys, vault passphrases, or private repository contents**.

## Development

```bash
python -m unittest discover -s tests -v
```

## License

MIT. See [LICENSE](LICENSE).
