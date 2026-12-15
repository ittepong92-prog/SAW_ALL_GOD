"""Local command for owner-approved zero-additional-cost repository missions."""
import argparse
import json
from pathlib import Path

from .github_api import GitHubClient, GitHubError
from .mission import Mission, MissionStore, Step, github_read_adapter, run_mission


def main():
    parser = argparse.ArgumentParser(description="GOD bounded repository mission")
    parser.add_argument("--state", default=str(Path.home() / ".god-private" / "mission.sqlite"))
    commands = parser.add_subparsers(dest="command", required=True)
    inspect = commands.add_parser("inspect")
    inspect.add_argument("--id", required=True)
    inspect.add_argument("--commit", required=True)
    inspect.add_argument("paths", nargs="+")
    inspect.add_argument("--approve", action="store_true")
    commands.add_parser("stop")
    args = parser.parse_args()
    path = Path(args.state).expanduser()
    if args.command == "stop":
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        with MissionStore(path) as store:
            store.stop()
        print("Stopped: future mission dispatches blocked in this state file.")
        return
    from .mission import REPOSITORY
    # Include the immutable commit in the mission identity to prevent a changed
    # ref from silently resuming a prior plan.
    mission = Mission(args.id + "-" + args.commit,
                      REPOSITORY, tuple(Step("read-" + str(i), "repo.read", p)
                                        for i, p in enumerate(args.paths)),
                      budget_microusd=0)
    if not args.approve:
        print("Preview only. No requests made. Re-run with --approve to inspect.")
        return
    try:
        adapter = github_read_adapter(GitHubClient(), ref=args.commit)
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        with MissionStore(path) as store:
            print(json.dumps(run_mission(store, mission, {"repo.read": adapter}), indent=2))
    except (GitHubError, ValueError, OSError) as exc:
        parser.exit(1, f"Mission stopped: {type(exc).__name__}\n")
