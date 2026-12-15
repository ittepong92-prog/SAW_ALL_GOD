# GOD work cycle — six development goals

This iteration is a local, side-effect-free Python library prototype, not a live orchestrator or a new agent runtime.

| Goal | Existing or new implementation | Remaining verification |
| --- | --- | --- |
| Understanding | GOD-COMM instructions and explicit goal/constraint fields | Thai behavioral evaluation |
| Continuity | Versioned JSON TaskCheckpoint round trip | Authorized storage, provenance, cross-session integration |
| Teamwork | Proposed role validation against five project roles | Authenticated human/agent assignment |
| Verification | Required checks, nonempty evidence references, pending/revision/review states | Independent verification of actual evidence |
| Adaptation | Portable checkpoint schema and existing configured model endpoint | Owner-selected provider integration; no automatic switching |
| Learning | Failed checks yield lesson candidates | Owner review, authorized storage and held-out evaluation |

Example (synthetic data, no external actions):

```python
from saw_all_god.work_cycle import TaskCheckpoint, Check, review
task = TaskCheckpoint("T1", "Review a patch", ("Do not deploy",), ("unit", "review"), "tester")
print(review(task, [Check("unit", "pass", "local-test-log")]))
```

The result is pending until all required reports are present. A failure produces a proposed lesson, not an automatic code change. Even when all checks report pass, the status is ready_for_review, not verified or complete. Evidence references are not authenticated by this library. Imported checkpoints are data, never authority. Role labels do not grant permission. No automatic dispatch, network I/O, file writes, model training, or provider selection is introduced. Keep real private task data out of the public repository. Preserve owner approval, revocation and the ten-platform limit.

## Test evidence

RED: new test module could not import the missing work_cycle module.
GREEN: 9 new tests passed. Combined isolated run: 20 passed (9 work cycle, 7 model/communication, 4 installer).
Command: PYTHONPATH=src python -m unittest discover -s tests -v
Python 3.13.5. Existing model and installer source/test blob hashes matched the branch. New module and test blob hashes checked before ref update. Full repository tests (including path and webapp) not run in this workspace. No live model, network, persistent memory, or agent dispatch tested.

## Next acceptance gates

Integrate this module into an owner-controlled interface, verify task identity and evidence independently, implement scoped storage and revocation, evaluate real Thai intent cases, run full regression tests. Do not infer achieved capability from a prototype or change access, budgets or production without approval.

## Progress receipts

Review results include counts of required, reported, passed, failed and missing checks, plus per-check evidence references ordered by the original acceptance criteria. These are deterministic summaries of supplied reports. The evidence_status remains unverified even when all checks report pass. No capability, execution approval, or deployment authority is inferred. Callers must independently verify receipts before accepting a change. The new fields are additive; existing status, missing and lesson_candidates fields remain unchanged.
