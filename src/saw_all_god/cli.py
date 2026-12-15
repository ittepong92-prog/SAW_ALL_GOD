import argparse
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

from .github_api import GitHubClient, GitHubError
from .model import ModelError, ask_model
from .paths import validate_repo_path


def parse_repository(value: str) -> tuple[str, str]:
    parts = value.split("/", 1)
    if len(parts) != 2 or not all(
        re.fullmatch(r"[A-Za-z0-9_.-]+", part) and part not in {".", ".."}
        for part in parts
    ):
        raise argparse.ArgumentTypeError("Repository must be written as OWNER/REPO")
    return parts[0], parts[1]


def repo_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("repository", type=parse_repository, metavar="OWNER/REPO")


def run(args) -> int:
    client = GitHubClient()
    if args.command == "repos":
        for repo in client.list_repositories():
            visibility = "private" if repo.get("private") else "public"
            print(f"{repo['full_name']}\t{visibility}\t{repo.get('description') or ''}")
        return 0

    owner, repo = args.repository
    if args.command == "inspect":
        metadata = client.get_repository(owner, repo)
        print(f"{metadata['full_name']} ({'private' if metadata['private'] else 'public'})")
        print(f"Default branch: {metadata['default_branch']}")
        if metadata.get("description"):
            print(metadata["description"])
        if args.path:
            content, _ = client.read_file(owner, repo, args.path, metadata["default_branch"])
            print(content, end="" if content.endswith("\n") else "\n")
        return 0

    if args.command == "ask":
        path = validate_repo_path(args.path)
        metadata = client.get_repository(owner, repo)
        content, _ = client.read_file(owner, repo, path, metadata["default_branch"])
        print(ask_model(args.question, path, content))
        return 0

    if args.command == "propose":
        path = validate_repo_path(args.path)
        local_file = Path(args.source)
        if not local_file.is_file():
            raise GitHubError(f"Source file does not exist: {local_file}")
        content = local_file.read_text(encoding="utf-8")
        if not args.confirm:
            print(f"Would create a branch, commit {path}, and open a PR titled: {args.title}")
            print("Re-run with --confirm to perform these GitHub writes.")
            return 0

        metadata = client.get_repository(owner, repo)
        base = metadata["default_branch"]
        ref = client.request("GET", f"{client.repo_path(owner, repo)}/git/ref/heads/{base}")
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
        slug = re.sub(r"[^a-z0-9]+", "-", args.title.lower()).strip("-")[:40] or "change"
        branch = f"saw-agent/{stamp}-{slug}"
        client.create_branch(owner, repo, branch, ref["object"]["sha"])
        current_file = client.get_file(owner, repo, path, branch)
        client.put_file(
            owner, repo, path, content, branch, f"SAW agent: {args.title}",
            current_file["sha"] if current_file else None,
        )
        pr = client.open_pull_request(
            owner, repo, args.title,
            "Proposed by SAW_ALL_GOD. Please review the diff and checks before merging.",
            branch, base,
        )
        print(f"Opened PR: {pr['html_url']}")
        return 0

    return 2


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="saw", description="User-controlled GitHub coding-agent MVP")
    commands = parser.add_subparsers(dest="command", required=True)

    repos = commands.add_parser("repos", help="list repositories visible to GITHUB_TOKEN")
    repos.set_defaults(command="repos")

    inspect = commands.add_parser("inspect", help="inspect a repository or read one file")
    repo_args(inspect)
    inspect.add_argument("--path", help="repository-relative file path")

    ask = commands.add_parser("ask", help="ask a configured model about one selected file")
    repo_args(ask)
    ask.add_argument("--path", required=True)
    ask.add_argument("--question", required=True)

    propose = commands.add_parser("propose", help="propose a single-file change through a pull request")
    repo_args(propose)
    propose.add_argument("--path", required=True, help="target path inside the repository")
    propose.add_argument("--source", required=True, help="local UTF-8 file containing the proposed content")
    propose.add_argument("--title", required=True, help="pull request title")
    propose.add_argument("--confirm", action="store_true", help="create a branch, commit, and pull request")

    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    try:
        code = run(args)
    except (GitHubError, ModelError, ValueError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        code = 1
    raise SystemExit(code)


if __name__ == "__main__":
    main()
