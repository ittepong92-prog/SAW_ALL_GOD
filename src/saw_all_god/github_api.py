import base64
import json
import os
import re
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

from .paths import validate_repo_path


API_URL = "https://api.github.com"


class NoRedirectHandler(HTTPRedirectHandler):
    def redirect_request(self, request, response, code, message, headers, new_url):
        return None


URL_OPENER = build_opener(NoRedirectHandler())


class GitHubError(RuntimeError):
    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status


class GitHubClient:
    def __init__(self, token: str | None = None):
        self.token = token or os.environ.get("GITHUB_TOKEN")
        if not self.token:
            raise GitHubError("Set GITHUB_TOKEN to a token with access to the target repositories")

    def request(self, method: str, path: str, payload: dict | None = None):
        body = json.dumps(payload).encode() if payload is not None else None
        request = Request(
            f"{API_URL}{path}",
            data=body,
            method=method,
            headers={
                "Accept": "application/vnd.github+json",
                "Authorization": f"Bearer {self.token}",
                "X-GitHub-Api-Version": "2022-11-28",
                "User-Agent": "SAW_ALL_GOD/0.1",
                **({"Content-Type": "application/json"} if body is not None else {}),
            },
        )
        try:
            with URL_OPENER.open(request, timeout=30) as response:
                raw = response.read()
        except HTTPError as exc:
            try:
                detail = json.loads(exc.read()).get("message", str(exc))
            except (json.JSONDecodeError, AttributeError):
                detail = str(exc)
            raise GitHubError(f"GitHub API returned {exc.code}: {detail}", exc.code) from exc
        except TimeoutError as exc:
            raise GitHubError("GitHub API request timed out") from exc
        except URLError as exc:
            raise GitHubError(f"Could not reach GitHub API: {exc.reason}") from exc
        if not raw:
            return None
        return json.loads(raw)

    @staticmethod
    def repo_path(owner: str, repo: str) -> str:
        pattern = r"[A-Za-z0-9_.-]+"
        if (
            not re.fullmatch(pattern, owner)
            or not re.fullmatch(pattern, repo)
            or owner in {".", ".."}
            or repo in {".", ".."}
        ):
            raise GitHubError("Repository owner and name must be valid GitHub path segments")
        return f"/repos/{quote(owner, safe='')}/{quote(repo, safe='')}"

    def list_repositories(self) -> list[dict]:
        result = []
        page = 1
        while True:
            query = urlencode({"affiliation": "owner,collaborator,organization", "per_page": 100, "page": page})
            batch = self.request("GET", f"/user/repos?{query}")
            result.extend(batch)
            if len(batch) < 100:
                return result
            page += 1

    def get_repository(self, owner: str, repo: str) -> dict:
        return self.request("GET", self.repo_path(owner, repo))

    def get_file(self, owner: str, repo: str, path: str, ref: str | None = None) -> dict | None:
        safe_path = validate_repo_path(path)
        encoded_path = "/".join(quote(part, safe="") for part in safe_path.split("/"))
        query = f"?{urlencode({'ref': ref})}" if ref else ""
        try:
            return self.request("GET", f"{self.repo_path(owner, repo)}/contents/{encoded_path}{query}")
        except GitHubError as exc:
            if exc.status == 404:
                return None
            raise

    def read_file(self, owner: str, repo: str, path: str, ref: str | None = None) -> tuple[str, str]:
        result = self.get_file(owner, repo, path, ref)
        if result is None:
            raise GitHubError("The requested file is missing", 404)
        if result.get("type") != "file" or result.get("encoding") != "base64":
            raise GitHubError("The requested path is missing, is not a file, or is too large for the Contents API")
        content = base64.b64decode(result["content"], validate=False).decode("utf-8")
        return content, result["sha"]

    def create_branch(self, owner: str, repo: str, branch: str, sha: str) -> None:
        self.request(
            "POST",
            f"{self.repo_path(owner, repo)}/git/refs",
            {"ref": f"refs/heads/{branch}", "sha": sha},
        )

    def put_file(self, owner: str, repo: str, path: str, content: str, branch: str, message: str, sha: str | None = None):
        safe_path = validate_repo_path(path)
        encoded_path = "/".join(quote(part, safe="") for part in safe_path.split("/"))
        payload = {
            "message": message,
            "content": base64.b64encode(content.encode("utf-8")).decode("ascii"),
            "branch": branch,
        }
        if sha:
            payload["sha"] = sha
        return self.request("PUT", f"{self.repo_path(owner, repo)}/contents/{encoded_path}", payload)

    def open_pull_request(self, owner: str, repo: str, title: str, body: str, head: str, base: str) -> dict:
        return self.request(
            "POST",
            f"{self.repo_path(owner, repo)}/pulls",
            {"title": title, "body": body, "head": head, "base": base},
        )

class PublicGitHubClient(GitHubClient):
    """Anonymous GET-only adapter for the single public GOD repository."""
    BASE = "/repos/ittepong92-prog/SAW_ALL_GOD"

    def __init__(self):
        # Never load an environment token or inherit authenticated dispatch.
        pass

    def request(self, method, path, payload=None):
        from urllib.parse import urlsplit, unquote
        if method != "GET" or payload is not None or not isinstance(path,str):
            raise GitHubError("Public adapter is read-only")
        if not path.startswith(self.BASE + "/"):
            raise GitHubError("Public adapter repository scope denied")
        parsed=urlsplit(path)
        tail=parsed.path[len(self.BASE):]
        allowed=(tail=="/git/ref/heads/main" and not parsed.query)
        allowed=allowed or bool(re.fullmatch(r"/git/trees/[a-f0-9]{40}",tail) and parsed.query=="recursive=1")
        if tail.startswith("/contents/") and re.fullmatch(r"ref=[a-f0-9]{40}",parsed.query):
            try:
                validate_repo_path(unquote(tail[len("/contents/"):]))
            except ValueError:
                raise GitHubError("Invalid public file path") from None
            allowed=True
        if not allowed or parsed.fragment or parsed.netloc or parsed.scheme:
            raise GitHubError("Public adapter operation denied")
        req=Request(API_URL+path,method="GET",headers={
            "Accept":"application/vnd.github+json","User-Agent":"SAW_ALL_GOD/0.1",
            "X-GitHub-Api-Version":"2022-11-28"})
        try:
            with URL_OPENER.open(req,timeout=20) as response:
                raw=response.read(2000001)
        except HTTPError as exc:
            status=exc.code
            exc.close()
            raise GitHubError("Public GitHub request denied or unavailable",status) from None
        except (TimeoutError,URLError):
            raise GitHubError("Public GitHub request unavailable") from None
        if len(raw)>2000000:
            raise GitHubError("Public GitHub response exceeds limit")
        return json.loads(raw)
