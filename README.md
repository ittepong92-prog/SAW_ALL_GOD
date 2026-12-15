# SAW_ALL_GOD

An open-source, user-controlled GitHub coding-agent foundation. It can inspect repositories, ask a configured OpenAI-compatible model about one selected file, and submit an explicitly approved single-file change as a pull request. It does not merge PRs, run repository code, or push changes to the default branch.

> This is an MVP foundation, not a feature-complete Copilot replacement. Review every model response and pull request. Repository contents sent to a model are disclosed to the endpoint you configure.

## Requirements

- Python 3.11+
- A GitHub Fine-grained Personal Access Token limited to the repositories you intend to use. For production, prefer a GitHub App installed only on selected repositories with **Contents: read/write** and **Pull requests: read/write** permissions.
- Optional: an OpenAI-compatible chat-completions endpoint for model questions.

Never commit tokens or model API keys. The web dashboard encrypts credentials and local question history in the browser with AES-GCM; a passphrase-derived key is not sent to the server. If you forget the passphrase, the encrypted vault cannot be recovered. Anyone with access to your unlocked browser profile can use its secrets.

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

The dashboard can:

- Read one selected repository file and send that file plus your question to your configured model endpoint.
- Prepare a change by taking the full desired file contents and, only after an explicit confirmation, create a branch and open a Pull Request.
- Save question/answer history inside the encrypted browser vault.

The model does not have direct GitHub write tools. Inspect the proposed file and review GitHub checks before merging a PR. The app does not execute shell commands or automatically merge changes.

> Use only on a trusted local machine. The GitHub PAT is sent to GitHub API; the model API key and selected source file are sent to the model endpoint only when you confirm a model request. Do not use a shared browser profile or send sensitive files to third-party model providers.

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
