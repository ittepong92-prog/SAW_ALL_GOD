# GOD bounded mission controller (P0)

Owner-approved development ceiling: USD 2.00. The new local mission ledger uses integer microdollars and a cumulative maximum reservation of 2,000,000 across missions in the same state database. No paid provider adapter is installed or called in this change. Budget reservations are conservative and not a provider billing meter. A provider-wide hard spend cap is not claimed; other app endpoints and other programs are outside this ledger.

## Run

After installing the branch, a trusted owner can run a multi-file read-only mission using the existing repository-scoped GitHub credential in GITHUB_TOKEN:

    saw-mission inspect --id audit1 --commit <40-character-sha> README.md pyproject.toml --approve

Omit --approve for preview only. The repository is fixed to SAW_ALL_GOD. The state file defaults to ~/.god-private/mission.sqlite; protect it with OS owner-only access. The ledger stores step IDs, status, plan hashes, deadline and reservations, not prompts, file contents or keys. Do not delete or recreate the state file to bypass the ceiling.

    saw-mission stop

Stop is persistent for that state file and prevents new dispatches. It cannot interrupt an already-running provider request. A crash after reservation leaves the step running; it is not automatically replayed. Ordinary independent read failures continue; authorization failures and provider limits stop. A resumed mission cannot change its plan. The default deadline is 15 minutes and maximum plan length is 32 steps.

## Remaining gates

- Integrate PR #15 ciphertext-only SQLite backup and repair conflict/offline restore behavior before release. Do not overwrite its branch.
- Connect trusted planner/model adapter only after live credential access, verified pricing, hard request limits and usage reconciliation; fail closed if price or quota is unknown. Existing chat endpoints are not yet governed by this ledger.
- Connect owner-facing chat mission controls, scoped tools, safe write proposals and independent test/review workflow.
- Verified commit signatures, protected branch review, integrated regression and owner-authorized release still required. No direct main writes, permissions changes or deployment.
