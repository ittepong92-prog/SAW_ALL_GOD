"""Bounded owner-authorized mission execution with a durable conservative budget.

This is a trusted-host API, not a sandbox. Model output cannot register adapters,
alter policy or authorize spending. Paid adapters require independently enforced
upper cost bounds; no paid provider adapter ships with this module.
"""
import hashlib
import json
import re
import sqlite3
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Callable

from .paths import validate_repo_path

REPOSITORY = "ittepong92-prog/SAW_ALL_GOD"
MAX_BUDGET = 2_000_000  # USD 2, in integer microdollars; never floating point.
MAX_STEPS = 32
MAX_RUNTIME_SECONDS = 900
ALLOWED = frozenset({"repo.read", "model.call"})


class MissionBlocked(RuntimeError):
    """Stop the mission; do not retry or try another credential."""


def literal(value):
    return isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9_.-]{1,100}", value) is not None


@dataclass(frozen=True)
class Step:
    name: str
    operation: str
    resource: str
    reserve_microusd: int = 0


@dataclass(frozen=True)
class Mission:
    mission_id: str
    repository: str
    steps: tuple[Step, ...]
    budget_microusd: int = MAX_BUDGET
    runtime_seconds: int = MAX_RUNTIME_SECONDS

    def __post_init__(self):
        if not literal(self.mission_id) or self.repository != REPOSITORY:
            raise ValueError("Mission scope is not authorized")
        if type(self.budget_microusd) is not int or not 0 <= self.budget_microusd <= MAX_BUDGET:
            raise ValueError("Budget exceeds owner ceiling")
        if type(self.runtime_seconds) is not int or not 1 <= self.runtime_seconds <= MAX_RUNTIME_SECONDS:
            raise ValueError("Invalid time limit")
        if not isinstance(self.steps, tuple) or not 1 <= len(self.steps) <= MAX_STEPS:
            raise ValueError("Invalid mission length")
        seen = set()
        for step in self.steps:
            if not isinstance(step, Step) or not literal(step.name) or step.name in seen:
                raise ValueError("Invalid or duplicate step")
            seen.add(step.name)
            if step.operation not in ALLOWED or type(step.reserve_microusd) is not int:
                raise ValueError("Operation or quote denied")
            if not isinstance(step.resource, str) or not 1 <= len(step.resource) <= 500:
                raise ValueError("Invalid resource")
            if step.operation == "repo.read":
                validate_repo_path(step.resource)
                if step.reserve_microusd != 0:
                    raise ValueError("Read adapter must have zero additional cost")
            elif not literal(step.resource) or not 0 < step.reserve_microusd <= MAX_BUDGET:
                raise ValueError("Paid model adapter requires a trusted maximum cost")

    def digest(self):
        # No prompts, output or credentials are stored in the state database.
        return hashlib.sha256(json.dumps(asdict(self), sort_keys=True).encode()).hexdigest()


class MissionStore:
    """Persistent reservations and checkpoints; keep this file on the trusted host."""
    def __init__(self, path):
        self.db = sqlite3.connect(path, timeout=5)
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS god_mission_control (
                name TEXT PRIMARY KEY
            );
            CREATE TABLE IF NOT EXISTS god_missions (
                id TEXT PRIMARY KEY, digest TEXT NOT NULL,
                deadline REAL NOT NULL, budget INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS god_mission_steps (
                mission TEXT NOT NULL, name TEXT NOT NULL,
                state TEXT NOT NULL, reserve INTEGER NOT NULL DEFAULT 0,
                PRIMARY KEY(mission, name)
            );
        """)

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()

    def close(self):
        self.db.close()

    def is_stopped(self):
        return self.db.execute("SELECT 1 FROM god_mission_control WHERE name='stop'").fetchone() is not None

    def stop(self):
        with self.db:
            self.db.execute("INSERT OR IGNORE INTO god_mission_control VALUES ('stop')")

    def start(self, mission):
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            row = self.db.execute("SELECT digest FROM god_missions WHERE id=?", (mission.mission_id,)).fetchone()
            if row and row[0] != mission.digest():
                raise ValueError("Existing mission cannot be changed or reset")
            if not row:
                self.db.execute("INSERT INTO god_missions VALUES (?,?,?,?)",
                                (mission.mission_id, mission.digest(),
                                 time.time() + mission.runtime_seconds, mission.budget_microusd))
                self.db.executemany("INSERT INTO god_mission_steps(mission,name,state) VALUES (?,?,'queued')",
                                    [(mission.mission_id, s.name) for s in mission.steps])

    def reserve(self, mission, step):
        """Atomically persist the maximum cost BEFORE executing a trusted adapter."""
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            if self.db.execute("SELECT 1 FROM god_mission_control WHERE name='stop'").fetchone():
                return "owner_stop"
            deadline, budget = self.db.execute("SELECT deadline,budget FROM god_missions WHERE id=?",
                                                (mission.mission_id,)).fetchone()
            if time.time() >= deadline:
                return "time_limit"
            # An uncertain interrupted operation stops this mission, not a replay.
            if self.db.execute("SELECT 1 FROM god_mission_steps WHERE mission=? AND state='running'",
                               (mission.mission_id,)).fetchone():
                return "interrupted_or_active"
            state = self.db.execute("SELECT state FROM god_mission_steps WHERE mission=? AND name=?",
                                    (mission.mission_id, step.name)).fetchone()[0]
            if state == "blocked":
                return "prior_denial"
            if state != "queued":
                return "skip"
            global_used = self.db.execute("SELECT COALESCE(SUM(reserve),0) FROM god_mission_steps").fetchone()[0]
            used = self.db.execute("SELECT COALESCE(SUM(reserve),0) FROM god_mission_steps WHERE mission=?",
                                   (mission.mission_id,)).fetchone()[0]
            if global_used + step.reserve_microusd > MAX_BUDGET or used + step.reserve_microusd > budget:
                return "budget_limit"
            self.db.execute("UPDATE god_mission_steps SET state='running',reserve=? WHERE mission=? AND name=?",
                            (step.reserve_microusd, mission.mission_id, step.name))
            return "execute"

    def finish(self, mission, step, state):
        if state not in ("succeeded", "failed", "blocked"):
            raise ValueError("Invalid result")
        with self.db:
            changed = self.db.execute("UPDATE god_mission_steps SET state=? WHERE mission=? AND name=? AND state='running'",
                                      (state, mission.mission_id, step.name)).rowcount
            if changed != 1:
                raise MissionBlocked("Checkpoint state changed")

    def report(self, mission, reason=None):
        rows = dict(self.db.execute("SELECT name,state FROM god_mission_steps WHERE mission=?",
                                    (mission.mission_id,)))
        steps = {step.name: rows[step.name] for step in mission.steps}
        total = self.db.execute("SELECT COALESCE(SUM(reserve),0) FROM god_mission_steps").fetchone()[0]
        state = ("blocked" if reason or any(s in ("blocked", "queued", "running") for s in steps.values())
                 else "partial" if "failed" in steps.values() else "succeeded")
        return {"mission_id": mission.mission_id, "state": state, "reason": reason,
                "steps": steps, "reserved_microusd": total, "remaining_microusd": MAX_BUDGET - total}


def run_mission(store: MissionStore, mission: Mission, adapters: dict[str, Callable]):
    """Continue ordinary independent failures; stop denial, deadline or uncertain execution.

    Adapters are trusted host callables. Paid adapters must enforce their quoted
    worst-case cost before dispatch; reservations are never refunded implicitly.
    Time limits gate new calls, not forcibly cancel calls already in progress.
    """
    store.start(mission)
    for step in mission.steps:
        adapter = adapters.get(step.operation)
        if not callable(adapter):
            return store.report(mission, "adapter_unavailable")
        decision = store.reserve(mission, step)
        if decision == "skip":
            continue
        if decision != "execute":
            return store.report(mission, decision)
        try:
            adapter(step)
        except MissionBlocked:
            store.finish(mission, step, "blocked")
            return store.report(mission, "authorization_or_provider_limit")
        except Exception:
            # No secrets, raw output or provider error details enter the ledger.
            store.finish(mission, step, "failed")
        else:
            store.finish(mission, step, "succeeded")
    return store.report(mission)


def github_read_adapter(client, *, ref):
    """Pinned repository and commit only; read multiple files without modifying GitHub."""
    if not isinstance(ref, str) or not re.fullmatch(r"[a-f0-9]{40}", ref):
        raise ValueError("Use an exact commit SHA")
    owner, repo = REPOSITORY.split("/")
    def read(step):
        if step.operation != "repo.read":
            raise MissionBlocked("Read-only adapter")
        from .github_api import GitHubError
        try:
            content, sha = client.read_file(owner, repo, validate_repo_path(step.resource), ref)
        except GitHubError as exc:
            if exc.status in (401, 403, 429):
                raise MissionBlocked("GitHub access or quota limit") from exc
            raise
        return {"path": step.resource, "sha": sha, "characters": len(content)}
    return read
