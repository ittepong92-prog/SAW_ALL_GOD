# SAW_ALL_GOD

An open-source, user-controlled GitHub coding-agent foundation. It can inspect repositories, ask a configured OpenAI-compatible model about one selected file, and submit an explicitly approved single-file change as a pull request. It does not merge PRs, run repository code, or push changes to the default branch.

> This is an MVP foundation, not a feature-complete Copilot replacement. Review every model response and pull request. Repository contents sent to a model are disclosed to the endpoint you configure.

## Requirements

- Python 3.11+
- A GitHub token with access to the repositories you intend to use. For production, prefer a GitHub App installed only on selected repositories with **Contents: read/write** and **Pull requests: read/write** permissions.
- Optional: an OpenAI-compatible chat-completions endpoint for `ask`.

Never commit tokens or model API keys. Use environment variables or a secret manager.

## Install

```bash
python -m venv .venv
. .venv/bin/activate
pip install -e .
export GITHUB_TOKEN="<token>"
```

## Commands

List repositories visible to the token:

```bash
saw repos
```

Inspect repository metadata or read a file:

```bash
saw inspect ittepong92-prog/SAW_ALL_GOD
saw inspect ittepong92-prog/SAW_ALL_GOD --path README.md
```

Ask a configured model about one selected file (up to 50,000 characters). Only that file and your question are sent to the configured endpoint:

```bash
export SAW_MODEL_BASE_URL="https://api.example.com/v1"
export SAW_MODEL_API_KEY="<model-key>"
export SAW_MODEL_NAME="your-model"
saw ask ittepong92-prog/SAW_ALL_GOD --path README.md --question "Summarize this project"
```

Prepare a one-file change from a local file and open a PR. Without `--confirm`, the command only explains the required operation and does not write to GitHub:

```bash
saw propose ittepong92-prog/SAW_ALL_GOD \
  --path docs/overview.md --source ./overview.md \
  --title "Add project overview" --confirm
```

The change is committed to a new `saw-agent/*` branch and submitted as a pull request against the repository's default branch. Review and merge it yourself. The agent cannot merge or delete repositories.

## Safety model

- Access is limited to the GitHub token's permissions; use a narrowly scoped GitHub App installation in production.
- Changes require an explicit `--confirm` and are submitted through a PR, never directly to the default branch.
- The MVP handles one file per proposal and does not execute shell commands or repository code.
- Model output is advisory; the model has no GitHub write tools.
- Treat repository files and model output as untrusted input. Do not send sensitive files to third-party model endpoints.

## Development

```bash
python -m unittest discover -s tests -v
```

## License

MIT. See [LICENSE](LICENSE).
