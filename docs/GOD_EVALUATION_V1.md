# GOD evaluation report V1 (proposal)

This read-only reporting module aggregates results from a fixed, externally recorded benchmark. It does not call models, execute generated code, change the agent, expand tools, or authorize actions. Scores are reported observations, not authenticated proof of intelligence.

## Run

```sh
PYTHONPATH=src python -m saw_all_god.eval_report /path/to/report.jsonl --expected 100
```

Each TEST record requires a unique integer index in the expected range, a group, and a Boolean pass field. Other event records do not contribute to scores. Missing cases remain missing; duplicates and malformed results are rejected. No private logs are included in this repository.

## Design review

- Existing work_cycle.py records acceptance checks and owner-reviewed lesson candidates. It does not verify evidence independently.
- Existing bricolage.py composes bounded, trusted read steps. It is not an unrestricted planner.
- Existing mission.py reserves resources and checkpoints owner-defined missions. It does not grant tools.
- Existing agent_profile.py defines honest capability reporting and owner approval.

The evaluator complements these modules without duplicating or modifying their controls. Use an independently maintained benchmark and inspect failures before accepting any change. Compare models on identical tasks, separately recording completion, accuracy, latency and failures. Do not equate a small fixed benchmark with general intelligence.

## Research references

- OpenAI, A practical guide to building AI agents: https://openai.com/business/guides-and-resources/a-practical-guide-to-building-ai-agents/
- OpenAI, Evaluate agent workflows: https://developers.openai.com/api/docs/guides/agent-evals
- Madaan et al., Self-Refine (2023): https://arxiv.org/abs/2303.17651
- OpenAI, The Hugging Face incident and the road ahead (2026): https://openai.com/index/hugging-face-incident-and-the-road-ahead/

The research motivates repeatable evaluation, human review and layered control. This change does not implement automated self-modification or reproduce security incidents.
