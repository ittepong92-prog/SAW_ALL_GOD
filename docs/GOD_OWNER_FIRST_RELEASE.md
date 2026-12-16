# GOD Owner-First — ten-mission integration P0

Owner authorized technical decisions within the existing SAW_ALL_GOD scope. Prefer a single chat input, minimal setup, reversible changes, verified evidence, and continue independent work on ordinary failures. Stop on denied authority, revocation, exhausted budget, or uncertain integrity. No production service, provider account, branch rule, or permission is changed.

| Mission | Delivered in this release | Remaining gate |
| --- | --- | --- |
| Persistent Memory | Existing AES-GCM browser vault preserved; version-checked writes under Web Locks; encrypted local export and authenticated import into an empty vault; opt-in Q&A history; separate local SQLite memory prototype | Cross-device cloud synchronization and automatic recall are not enabled. Reload still requires the passphrase. |
| Bootstrap | Reviewed GOD-COMM, identity, governance, local installer and work-cycle modules from PR #1; shared communication prompt now used by bounded model route | Live behavioral evaluation |
| Model API | Existing fixed GPT-5.4 mini route, $0.10 reservation per attempted call, cumulative $2 local ledger, no retries; old unbounded web ask route retired | Real provider key/access and billing verification; explicit CLI model calls are outside this web ledger |
| Autonomous Mission | Existing seven-step pinned repository audit moved to the main dashboard; owner overview uses the existing ledger | General autonomous planning or code execution not enabled |
| Tool Chaining | Reviewed read-only chain library and exact-scope tool router used by owner overview to compose ledger and host status | Live external adapter integrations |
| Runtime Core | Reviewed queue, checkpoint and memory primitives; active web missions retain one authoritative MissionStore | Queue worker is not connected to the live web runtime or scheduler |
| Device Control | Reviewed capability-policy and read-only diagnostics; overview reports host platform and Python version | No screen capture, input injection, or remote control is enabled; GUI self-test not imported |
| Learning | Outcome counters in actual ledger, review and lesson-candidate prototype | No automatic policy rewriting, training or persistent feedback automation |
| Mobile Access | Responsive touch targets and local encrypted backup transfer; existing private access guard retained | Real iPhone and authenticated remote host testing; localhost on Windows is not a mobile remote endpoint |
| Final Integration | Additive release on current main, no new runtime dependencies or changes to Vault format | Verify CI and deploy only a signed reviewed release |

## Use

- Use GOD CHAT for public repository reads without a GitHub PAT. A PAT is optional for reads and required for explicitly reviewed PR submission. No anonymous writes or fallback to other credentials on a denial.
- OpenAI API key stays in the existing encrypted browser vault. The fixed model sends only the approved message and selected source from the public GOD repository. No tools are attached. The ledger reservation is deliberately conservative, not a provider-side spending limit. Official snapshot and standard token rates verified 2026-12-16: https://developers.openai.com/api/docs/models/gpt-5.4-mini
- To retain encrypted Q&A, explicitly enable the checkbox. History is not automatically sent to the model.
- Export the last saved encrypted Vault in advanced settings; restore using its original passphrase only in a browser origin that has no Vault. An existing Vault is never overwritten by import. Do not store backup files in this public repository. Reload all older tabs when upgrading: previous releases do not participate in the new browser lock.
- The owner overview uses no paid model call. It reports actual reservations, step counts, and limited local host diagnostics; a count is evidence of past execution, not proof of autonomous learning.

## Evidence

Local Windows Python 3.15.2: 148 tests passed. Node vault snapshot conflict tests, JavaScript syntax and Python compilation passed. Isolated Edge browser smoke passed: synthetic save/reload, encrypted export, correct-passphrase restore, wrong-passphrase rejection, stale-tab write rejection, import-over-existing-vault rejection, owner overview, 390 px mobile layout and no JavaScript exceptions. Run on Windows with `node tests/browser_owner_smoke.cjs` (Node 24 and Edge installed). A real anonymous GitHub read verified README.md at base e2ab9f6b250620e046b37bf1d939a0cbf24f501e. Local device diagnostics confirmed Windows and Python, with screen not requested. Model API spend during validation: USD 0; provider transport simulated in tests. No user's live Vault was read or modified.

Source history: reviewed additive files from PRs #1, #9 and #11; earlier PR #21 integrated #2, #4, #6, #13. PR #9 includes the compatible runtime/memory and chain work from #5 and #8. Do not merge overlapping unsigned source branches wholesale. PR #14/#15/#17 cloud synchronization and conflicting UI remain excluded.
