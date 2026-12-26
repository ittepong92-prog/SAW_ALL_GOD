# Read-only Pull Request queue

Use the PR queue to prioritize review before a development session. It does not approve or merge a PR, even when the current authenticated GitHub actor is the author. It does not infer CI status, mergeability, a clean diff, or signed-commit compliance from a list response.

## Run

With an already configured GitHub token authorized for this repository:

    PYTHONPATH=src python -m saw_all_god.pr_queue

The command sends only GET requests for the authenticated actor and the open PR list of this exact repository. It does not use an AI provider or write to GitHub.

A client with a connected GitHub account can instead export the original PR-list JSON response and evaluate it offline:

    PYTHONPATH=src python -m saw_all_god.pr_queue --input pull_list.json --actor YOUR_GITHUB_LOGIN

Do not commit the exported snapshot or credentials. The offline actor value is only a supplied comparison label, not authentication. At 100 results the queue explicitly reports incomplete pagination.

## Interpretation

- review_required: inspect the exact head diff and CI, then follow native review requirements.
- draft: author has not marked it ready.
- non_default_target: inspect its dependent branch; do not assume main is the target.
- external_head: outside the explicitly authorized repository.
- self_review_unavailable: use a separately authorized reviewer where native GitHub requires it. Never bypass an active rule.

The output always sets merge_authorized=false. This module is advisory; existing owner-control rules and the existing risk-based merge controller remain unchanged. It does not grant permission to execute code, trigger model calls, or merge.

## Verification

    PYTHONPATH=src python -m unittest discover -s tests -p test_pr_queue.py -v

Tests cover same-author detection, drafts, forks, stacked targets, malformed and duplicate records, bounded GET-only scope, complete/incomplete listing, and terminal control characters. No live write or provider inference is required.
