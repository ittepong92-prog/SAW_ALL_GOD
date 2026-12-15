# Risk-based Auto Merge — owner activation checklist

Status: proposed, OFF by default. No repository settings changed and no PR merged. Separate from integration PR #9.

## Policy

Only additions or modifications to these exact regular Markdown paths are candidates: docs/low-risk/notes.md, docs/low-risk/examples.md, docs/low-risk/changelog.md. Treat them as non-authoritative documentation, never executable instructions, policy or runtime input. No other paths qualify. Mixed, renamed, removed, copied, executable, symlink, truncated, oversized, fork and draft PRs are blocked. Each change is capped at 500 diff lines per file. Tests, UI/code, dependencies, identity, governance, security, memory, permissions, workflows, production and the merge policy itself require owner review. The controller is restricted to this repository and main.

## Owner setup (after review and merging this proposal)

1. Review CODEOWNERS on main and verify that the repository owner is the only default code owner. In Settings > Rules > Rulesets create an Active ruleset targeting main: require a pull request, require code owner review, dismiss stale approvals, require status checks (god-ci, source GitHub Actions), require branches up to date, restrict deletions, block force pushes. Allow zero general approvals for the three exempt files; if unavailable or higher review count is set, automatic merge remains blocked until those reviews are satisfied. No app or token bypass, no direct push to main. Verify actual rules and app permissions independently. Do not restrict all updates to main in a way that prevents the approved controller from merging via normal rules.
2. Keep native Allow auto-merge OFF for general PRs; this controller uses the REST squash merge endpoint with the exact tested head SHA only after the CI workflow succeeds. Enable squash merging. Do not give general write credentials or enable other auto-merge mechanisms.
3. Review Actions permissions and billing; use GitHub-hosted public-repository runner only if included at no additional charge. Keep default token read-only. The trusted workflow explicitly requests its narrow merge permissions; do not grant rule bypass. Disable unused deployment workflows.
4. Run CI and inspect the check name/source. Test in a separate owner-approved sandbox before live activation, including high-risk and mixed PRs, stale CI, revoked access, no rule bypass, actual code-owner enforcement, and a benign eligible documentation PR. The initial policy checks for GitHub Actions integration ID 15368; if it differs in the actual API response, leave disabled pending owner-reviewed correction.
5. Only after those gates, set repository Actions variable GOD_LOW_RISK_AUTOMERGE=enabled. Remove it or change to disabled to stop new merge jobs; cancel any in-flight runs and revoke the workflow's write access if immediate stop is needed.

The merge controller checks native branch rules through REST and fails closed on missing rules, unexpected events or API failures. It does not itself prove the bypass list, app access, effective CODEOWNERS, or enforcement on live GitHub: owner must verify those before activation. No untrusted PR checkout or artifacts in the privileged workflow. Native GitHub rules remain the final enforcement boundary. GitHub token-generated merges may not trigger downstream push workflows; intentionally do not rely on this for deployment.

## Evidence

Local Python 3.13: RED missing module; GREEN 12/12 targeted policy/controller tests, mocked GitHub responses, no network merge. Full repository regression and live Actions integration remain pending. No new dependencies, provisioning, permission or billing changes.
