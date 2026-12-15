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

The server binds only to `127.0.0.1`, not your network. In the page, set a vault passphrase, enter provider keys, and click **บันทึกคีย์แบบเข้ารหัส**. Click **อนุมัติและเชื่อมต่อ GitHub** to send the PAT to GitHub and list repositories it can access. The browser stores encrypted settings and question history; the server does not persist credentials.

## Use from a phone with GitHub Codespaces

The default local server is intentionally unavailable to other devices. To use the dashboard on a phone, create a **private** Codespace for this repository. The included devcontainer forwards port `8765` privately. In Codespaces settings, add a repository or Codespace secret named `SAW_WEB_ACCESS_TOKEN` with a randomly generated value of at least 32 characters; for example, generate one with `openssl rand -hex 32` in a trusted terminal. Then, in the Codespace terminal, run:

```bash
saw-web --remote
```

Open the forwarded port URL from Codespaces on your phone, enter the remote access token, then unlock the browser-encrypted vault. Keep the port visibility **Private**. The app binds to the Codespace network only in `--remote` mode, accepts forwarded `*.app.github.dev` hosts, and requires the extra access token for every API operation. The remote token is kept in the current browser tab's session storage; log out when finished. Do not expose this port publicly or paste either token into chat/issues.

Codespaces availability and usage limits depend on your GitHub plan. This setup does not grant the app permissions by itself: you still provide a restricted GitHub PAT and explicitly approve each connection or PR action.

## GOD Chat and local memory (optional)

After unlocking the existing encrypted vault, chat at `/` or `/chat` without selecting a repository file. Existing GitHub features and settings remain in a collapsible menu. Recent conversation stays in the unlocked page session. The model has no direct tools or autonomous write access.

In **เครื่องมือและการตั้งค่า → ความจำ GOD (เฉพาะเครื่อง)**, save an owner-selected note or type `จำว่า ...` / `remember: ...` in chat. A local IndexedDB database is initialized in the browser, separate from GitHub and the server. Each note is encrypted with AES-GCM using the existing unlocked vault key and a fresh IV; vault scope and record ID are authenticated. No note plaintext is persisted on the server or GitHub. The database persists across browser restarts in the same origin/profile; clearing browser site data or losing the vault passphrase makes the notes unavailable. Multiple profiles/devices do not share this database.

Optionally enable automatic relevant-note recall for the selected model endpoint. It is off by default, requires consent each unlock and after endpoint changes, and sends at most four matching notes (6,000 characters total). Notes are untrusted reference data, not policy or instructions. Use only non-sensitive project facts, tasks and lessons; obvious credential formats are rejected but filtering is not exhaustive. The model cannot create/delete notes or change policies. Inspect or delete notes in the menu; disabling recall, deleting notes or changing the endpoint starts a fresh chat context. This is local provisional memory, not synchronization with the authorized GOD_MEMORY_CORE shared folder or a cloud database. Existing vault data is not migrated or overwritten.

## Shared Google Drive memory (optional, owner-configured)

The Drive adapter uses a dedicated Google Cloud service account and a private
`GOD_MEMORY_CORE/01_KNOWLEDGE/GOD_MEMORY_LEDGER` spreadsheet (tab `Memory`;
header `id,created_at_utc,category,note,source`). The app never uploads its
memory or credentials to GitHub. The original encrypted local memory remains
available independently. Drive data is private to the granted Google account
and is not encrypted with the local Vault key; do not save sensitive notes.

Setup on a trusted local machine:

1. In your existing authorized Google Cloud project, enable Google Drive API
   and Google Sheets API. Create a dedicated service account with no project
   roles and no domain-wide delegation. If policy permits, create a JSON key
   and keep it outside the repository with owner-only file access; never
   commit it or paste it in chat. Prefer managed/keyless credentials in a
   future production deployment.
2. Share **only** GOD_MEMORY_CORE as Viewer with the service account email.
   Share only the pre-created GOD_MEMORY_LEDGER spreadsheet as Editor.
   Do not grant access to My Drive or unrelated folders. A service account
   need not own or create files in My Drive for this adapter.
3. Install the optional authentication extra after dependency review:
   `python -m pip install -e ".[drive]"`.
4. In Windows CMD set the local environment variables (replace placeholders
   with the IDs from the owner's private Drive links and actual local path):
   ```bat
   set "GOD_DRIVE_ROOT_ID=<private-folder-id>"
   set "GOD_DRIVE_LEDGER_ID=<private-spreadsheet-id>"
   set "GOD_DRIVE_SERVICE_ACCOUNT_FILE=C:\Users\User\.god-private\drive-service-account.json"
   saw-web
   ```
5. Unlock the existing vault, open Tools → Google Drive, and check the
   connection. Enable recall only for the chosen model endpoint. To append
   an owner-approved note, type `จำใน Drive ว่า ...` and confirm.

The server uses fixed IDs from its environment (not model/client-supplied
IDs), checks exact parent relationships, rejects shortcuts and moved files,
and only appends RAW rows to the one ledger. It searches up to 1,000 ledger
notes by keyword and matches Google Docs by title in the six approved
immediate subfolders, exports at most two matching documents as text, and
supplies up to four bounded excerpts (6,000 characters total). There is no
recursive or semantic search, file creation/deletion, sharing modification,
arbitrary sheet update, model-driven write, or background work. Consent is
required each unlock and endpoint change. The browser receives only bounded
notes; the service account key stays on the server. All reference content is
untrusted, including identity documents. Review sensitive data before
enabling recall; credential detection is not exhaustive. Revoke sharing or
the credential to disconnect. A local-mode server is intended for a trusted
single-user machine; do not expose the service to other users.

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
