"""A bounded, zero-additional-cost repository audit agent.

The deterministic planner selects only trusted inventory entries. Repository
content is untrusted data and is never executed, interpreted as instructions,
or passed to a provider. Verified means Git blob integrity, not code correctness.
"""
import hashlib
import re

from .github_api import GitHubError
from .mission import Mission, MissionBlocked, REPOSITORY, Step, literal, run_mission

CHECKS = {
    "identity": ("AGENTS.md", "AGENT_PROFILE.md"),
    "memory": ("src/saw_all_god/drive_memory.py", "src/saw_all_god/memory_core.py", "src/saw_all_god/web/app.js"),
    "budget": ("src/saw_all_god/mission.py",),
    "model": ("src/saw_all_god/model.py",),
    "tools": ("src/saw_all_god/github_api.py",),
    "test": (".github/workflows/god-ci.yml",),
    "docs": ("README.md",),
}


def blob_sha(text):
    raw = text.encode("utf-8")
    return hashlib.sha1(b"blob " + str(len(raw)).encode("ascii") + b"\x00" + raw).hexdigest()


def plan_audit(mission_id, ref, goal="all"):
    if not literal(mission_id) or len(mission_id) > 55:
        raise ValueError("Invalid audit ID")
    if not isinstance(ref, str) or not re.fullmatch(r"[a-f0-9]{40}", ref):
        raise ValueError("Audit requires an immutable commit SHA")
    if not isinstance(goal, str) or (goal != "all" and goal not in CHECKS):
        raise ValueError("Unsupported audit goal")
    names = tuple(CHECKS) if goal == "all" else (goal,)
    return Mission(mission_id + "-" + ref, REPOSITORY,
                   tuple(Step(name, "repo.read", CHECKS[name][0]) for name in names),
                   budget_microusd=0)


def audit(store, client, mission_id, ref, goal="all"):
    plan = plan_audit(mission_id, ref, goal)
    owner, repo = REPOSITORY.split("/")
    store.db.execute("""
        CREATE TABLE IF NOT EXISTS god_audit_receipts (
            mission TEXT NOT NULL, name TEXT NOT NULL,
            path TEXT NOT NULL, sha TEXT NOT NULL, size INTEGER NOT NULL,
            state TEXT NOT NULL, PRIMARY KEY(mission,name)
        )
    """)

    def record(step, path, sha, size, state):
        with store.db:
            store.db.execute("INSERT OR IGNORE INTO god_audit_receipts VALUES (?,?,?,?,?,?)",
                             (plan.mission_id, step.name, path, sha, size, state))

    def inspect(step):
        for path in CHECKS[step.name]:
            try:
                content, sha = client.read_file(owner, repo, path, ref)
            except GitHubError as exc:
                if exc.status in (401, 403, 429):
                    raise MissionBlocked("Access or quota denied") from exc
                # Missing/non-text file is represented as an explicit 404 by
                # GitHubClient; no fallback on transport or server failures.
                if exc.status == 404:
                    continue
                raise
            if not isinstance(content, str) or len(content) > 250_000:
                raise ValueError("File is outside the audit text limit")
            if not isinstance(sha, str) or blob_sha(content) != sha:
                raise MissionBlocked("Blob integrity check failed")
            record(step, path, sha, len(content.encode("utf-8")), "verified")
            return
        record(step, CHECKS[step.name][0], "", 0, "missing")
        raise ValueError("Expected file unavailable")

    result = run_mission(store, plan, {"repo.read": inspect})
    rows = {name: {"path": path, "sha": sha, "bytes": size, "state": state}
            for name, path, sha, size, state in store.db.execute(
                "SELECT name,path,sha,size,state FROM god_audit_receipts WHERE mission=?",
                (plan.mission_id,))}
    result["commit"] = ref
    result["checks"] = {}
    for step in plan.steps:
        state = result["steps"][step.name]
        receipt = rows.get(step.name)
        if receipt and (state == "succeeded" or (state == "failed" and receipt["state"] == "missing")):
            result["checks"][step.name] = receipt
        else:
            result["checks"][step.name] = {"state": "unverified", "path": step.resource}
            if state == "succeeded":
                result["state"] = "blocked"
                result["reason"] = "receipt_missing"
    return result
