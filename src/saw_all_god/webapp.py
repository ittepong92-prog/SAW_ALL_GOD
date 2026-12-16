import argparse
import hmac
import json
import os
import re
import sqlite3
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote, urlsplit
from uuid import uuid4

from .github_api import GitHubClient, GitHubError, PublicGitHubClient
from .model import ModelError, ask_model
from .paths import validate_repo_path
from .awakening import audit, CHECKS
from .mission import MissionStore, REPOSITORY
from .chat import discover, validate_message, safe_entry
from .coding import generate, parse_proposal, allowed_proposal_path
from .owner_overview import overview
from .local_ai import local_reply, validate_messages
from .managed_openai import managed_reply


MAX_REQUEST_BYTES = 300_000
STATIC_DIR = Path(__file__).with_name("web")


def required_text(payload: dict, key: str, max_length: int, *, allow_empty: bool = False) -> str:
    value = payload.get(key)
    if not isinstance(value, str) or len(value) > max_length or (not allow_empty and not value.strip()):
        raise ValueError(f"Invalid or missing field: {key}")
    return value


def repository_name(value: str) -> tuple[str, str]:
    parts = value.split("/")
    if len(parts) != 2 or not all(
        re.fullmatch(r"[A-Za-z0-9_.-]+", part) and part not in {".", ".."}
        for part in parts
    ):
        raise ValueError("Repository must be written as OWNER/REPO")
    return parts[0], parts[1]


def _response_json(handler: BaseHTTPRequestHandler, status: int, data: dict) -> None:
    body = json.dumps(data).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Content-Length", str(len(body)))
    handler.send_header("Cache-Control", "no-store")
    handler.send_header("X-Content-Type-Options", "nosniff")
    handler.end_headers()
    handler.wfile.write(body)


class AgentHandler(BaseHTTPRequestHandler):
    server_version = "SAWLocal/0.1"

    def log_message(self, format, *args):
        return

    def _allowed_host(self) -> bool:
        host = self.headers.get("Host", "").lower()
        if getattr(self.server, "remote_access", False):
            hostname = urlsplit(f"//{host}").hostname
            return bool(hostname and hostname.endswith(".app.github.dev"))
        port = self.server.server_port
        return host in {f"127.0.0.1:{port}", f"localhost:{port}"}

    def _allowed_origin(self) -> bool:
        origin = self.headers.get("Origin")
        if origin is None:
            return True
        host = self.headers.get("Host", "").lower()
        if getattr(self.server, "remote_access", False):
            return origin == f"https://{host}" and host.endswith(".app.github.dev")
        port = self.server.server_port
        return origin in {f"http://127.0.0.1:{port}", f"http://localhost:{port}"}

    def _authorized(self) -> bool:
        if not getattr(self.server, "remote_access", False):
            return True
        supplied = self.headers.get("X-SAW-Access-Token", "")
        expected = self.server.access_token
        return hmac.compare_digest(supplied, expected)

    def _send_static(self, filename: str, content_type: str) -> None:
        body = (STATIC_DIR / filename).read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; connect-src 'self'; img-src 'self' data:; "
            "style-src 'self'; script-src 'self'; object-src 'none'; form-action 'self'; "
            "base-uri 'none'; frame-ancestors 'none'",
        )
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if not self._allowed_host():
            _response_json(self, 403, {"error": "Use this app through localhost or its private Codespaces URL"})
            return
        route = urlsplit(self.path).path
        if route == "/api/health":
            if not self._authorized():
                _response_json(self, 401, {"remote_auth_required": True, "error": "Enter the remote access token"})
                return
            health = {"status": "ok", "remote_auth_required": getattr(self.server, "remote_access", False)}
            if self._local_ai_enabled():
                health["local_ai_enabled"] = True
            if self._managed_openai_enabled():
                health["managed_openai_enabled"] = True
            _response_json(self, 200, health)
            return
        static_files = {
            "/": ("index.html", "text/html; charset=utf-8"),
            "/app.js": ("app.js", "text/javascript; charset=utf-8"),
            "/vault_store.js": ("vault_store.js", "text/javascript; charset=utf-8"),
            "/styles.css": ("styles.css", "text/css; charset=utf-8"),
        }
        if route not in static_files:
            _response_json(self, 404, {"error": "Not found"})
            return
        filename, content_type = static_files[route]
        self._send_static(filename, content_type)

    def do_POST(self):
        if not self._allowed_host() or not self._allowed_origin():
            _response_json(self, 403, {"error": "Request origin is not allowed"})
            return
        if not self._authorized():
            _response_json(self, 401, {"error": "Remote access token is missing or invalid"})
            return
        if self.headers.get_content_type() != "application/json":
            _response_json(self, 415, {"error": "Content-Type must be application/json"})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            _response_json(self, 400, {"error": "Invalid Content-Length"})
            return
        if length <= 0 or length > MAX_REQUEST_BYTES:
            self.close_connection = True
            _response_json(self, 413, {"error": "Request body is empty or too large"})
            return
        try:
            payload = json.loads(self.rfile.read(length))
            if not isinstance(payload, dict):
                raise ValueError("Request body must be a JSON object")
            route = urlsplit(self.path).path
            if route == "/api/repos":
                result = self._list_repositories(payload)
            elif route == "/api/ask":
                raise ValueError("Use the bounded GOD chat instead of the legacy model route")
            elif route == "/api/owner/overview":
                result = self._overview(payload)
            elif route == "/api/chat/local":
                result = self._chat_local(payload)
            elif route == "/api/chat/openai":
                result = self._chat_openai(payload)
            elif route == "/api/chat/model":
                result = self._chat_model(payload)
            elif route == "/api/chat/propose":
                result = self._chat_propose(payload)
            elif route == "/api/chat":
                result = self._chat(payload)
            elif route == "/api/mission/audit":
                result = self._audit(payload)
            elif route == "/api/propose":
                result = self._propose(payload)
            else:
                _response_json(self, 404, {"error": "Not found"})
                return
        except (ValueError, KeyError, json.JSONDecodeError) as exc:
            _response_json(self, 400, {"error": str(exc)})
            return
        except (GitHubError, ModelError) as exc:
            _response_json(self, 502, {"error": str(exc)})
            return
        _response_json(self, 200, result)

    @staticmethod
    def _client(payload: dict) -> GitHubClient:
        token = required_text(payload, "github_token", 10_000)
        return GitHubClient(token)

    def _list_repositories(self, payload: dict) -> dict:
        repos = self._client(payload).list_repositories()
        return {
            "repositories": [
                {
                    "full_name": repo["full_name"],
                    "private": repo.get("private", False),
                    "default_branch": repo.get("default_branch", "main"),
                    "description": repo.get("description") or "",
                }
                for repo in repos
            ]
        }

    def _ask(self, payload: dict) -> dict:
        client = self._client(payload)
        owner, repo = repository_name(required_text(payload, "repository", 200))
        path = validate_repo_path(required_text(payload, "path", 500))
        question = required_text(payload, "question", 10_000)
        metadata = client.get_repository(owner, repo)
        content, _ = client.read_file(owner, repo, path, metadata["default_branch"])
        answer = ask_model(
            question,
            path,
            content,
            base_url=required_text(payload, "model_base_url", 2_000),
            api_key=required_text(payload, "model_api_key", 10_000),
            model=required_text(payload, "model_name", 300),
        )
        return {"answer": answer}

    def _read_client(self,payload):
        token=payload.get("github_token")
        if token is None or token=="":
            return PublicGitHubClient()
        return self._client(payload)

    def _overview(self,payload):
        if payload!={"approved":True}:
            raise ValueError("Explicit overview approval required")
        path=getattr(self.server,"mission_state_path",Path.home()/".god-private"/"mission.sqlite")
        try:
            path.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
            with MissionStore(path) as store:
                return overview(store)
        except (sqlite3.Error,OSError):
            raise ValueError("Mission state unavailable") from None

    def _local_ai_enabled(self):
        return bool(getattr(self.server, "local_ai_enabled", False)
                    and not getattr(self.server, "remote_access", False))

    def _chat_local(self, payload):
        if not self._local_ai_enabled():
            raise ValueError("Local AI is not enabled on this server")
        if set(payload) != {"approved", "messages"} or payload["approved"] is not True:
            raise ValueError("Explicit local AI request required")
        messages = payload["messages"]
        validate_messages(messages)
        path = getattr(self.server, "mission_state_path", Path.home()/".god-private"/"mission.sqlite")
        try:
            path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            with MissionStore(path) as store:
                if store.is_stopped():
                    return {"state": "blocked", "answer": "Owner stopped missions"}
                answer = local_reply(messages)
                if store.is_stopped():
                    return {"state": "blocked", "answer": "Owner stopped missions"}
                return {"state": "succeeded", "answer": answer}
        except (sqlite3.Error, OSError):
            raise ValueError("Mission state unavailable; local AI stopped") from None

    def _managed_openai_enabled(self):
        key = getattr(self.server, "managed_openai_key", None)
        return isinstance(key, str) and bool(key.strip()) and len(key) <= 10000

    def _chat_openai(self, payload):
        if not self._managed_openai_enabled():
            raise ValueError("OpenAI is not configured on this server")
        if not self.headers.get("Origin") or not self._allowed_origin():
            raise ValueError("An authorized same-origin browser is required")
        if set(payload) != {"approved", "messages", "request_id"} or payload["approved"] is not True:
            raise ValueError("Explicit OpenAI request required")
        request_id = required_text(payload, "request_id", 50)
        if not re.fullmatch(r"[a-zA-Z0-9-]{1,50}", request_id):
            raise ValueError("Invalid request ID")
        messages = payload["messages"]
        validate_messages(messages)
        path = getattr(self.server, "mission_state_path", Path.home()/".god-private"/"mission.sqlite")
        try:
            path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            with MissionStore(path) as store:
                return managed_reply(store, request_id, messages, self.server.managed_openai_key)
        except (sqlite3.Error, OSError):
            raise ValueError("Mission state unavailable; OpenAI stopped") from None

    def _chat_model(self, payload: dict) -> dict:
        if payload.get("approved") is not True:
            raise ValueError("Explicit approval for OpenAI request required")
        if set(payload) - {"approved","message","github_token","model_api_key","mode","request_id"}:
            raise ValueError("Unsupported model parameters")
        message = required_text(payload,"message",4000)
        mode = required_text(payload,"mode",10)
        if mode not in {"ask","code"}:
            raise ValueError("Invalid mode")
        request_id = required_text(payload,"request_id",50)
        if not re.fullmatch(r"[a-zA-Z0-9-]{1,50}",request_id):
            raise ValueError("Invalid request ID")
        key = required_text(payload,"model_api_key",10000)
        validate_message(message,draft=True)
        path = getattr(self.server,"mission_state_path",Path.home()/".god-private"/"mission.sqlite")
        try:
            path.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
            with MissionStore(path) as store:
                if store.is_stopped():
                    return {"state":"blocked","reason":"owner_stop","answer":"Owner stopped missions","files":[],"model_calls":0}
                context = discover(self._read_client(payload),message,draft=True)
                if mode == "code" and not context["files"]:
                    raise ValueError("No relevant file found for replacement")
                context = {k:context[k] for k in ("repository","commit","files")}
                if mode == "code":
                    message += "\nReturn ONLY a JSON object with keys path, content (complete replacement file), title. Use only the discovered file. No markdown fences."
                result = generate(store,request_id,message,context,key)
                if mode == "code" and result["model_calls"]:
                    try:
                        result["proposal"] = parse_proposal(result["answer"],context)
                    except (ValueError,TypeError,KeyError):
                        result["proposal_error"] = "No valid complete proposal; no write performed"
                return result
        except (sqlite3.Error,OSError):
            raise ValueError("Mission state unavailable; model stopped") from None

    def _chat_propose(self,payload:dict)->dict:
        if payload.get("approved") is not True or set(payload)-{"approved","github_token","proposal"}:
            raise ValueError("Explicit review and PR approval required")
        proposal=payload.get("proposal")
        if not isinstance(proposal,dict) or set(proposal)!={"path","content","title","base_commit","base_blob"}:
            raise ValueError("Invalid proposal")
        path=allowed_proposal_path(proposal["path"])
        commit,sha=proposal["base_commit"],proposal["base_blob"]
        checked=parse_proposal(json.dumps({k:proposal[k] for k in ("path","content","title")}),
                               {"commit":commit,"files":[{"path":path,"sha":sha}]})
        db=getattr(self.server,"mission_state_path",Path.home()/".god-private"/"mission.sqlite")
        try:
            db.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
            with MissionStore(db) as store:
                if store.is_stopped():
                    raise ValueError("Owner stopped missions")
                client=self._client(payload)
                owner,repo=REPOSITORY.split("/")
                base=client.repo_path(owner,repo)
                current=client.request("GET",f"{base}/git/ref/heads/main")["object"]["sha"]
                if current!=commit:
                    raise ValueError("Main changed; regenerate proposal")
                tree=client.request("GET",f"{base}/git/trees/{commit}?recursive=1")
                if tree.get("truncated") is not False:
                    raise ValueError("Incomplete inventory")
                matches=[e for e in tree["tree"] if e.get("path")==path and safe_entry(e) and e.get("sha")==sha]
                if len(matches)!=1:
                    raise ValueError("Source changed or is not a permitted existing file")
                import hashlib
                branch="god-proposal/"+hashlib.sha256(json.dumps(checked,sort_keys=True).encode()).hexdigest()[:24]
                if store.is_stopped():
                    raise ValueError("Owner stopped missions")
                client.create_branch(owner,repo,branch,commit)
                if store.is_stopped():
                    raise ValueError("Owner stopped missions before file update")
                client.put_file(owner,repo,path,checked["content"],branch,"GOD: "+checked["title"],sha)
                if store.is_stopped():
                    raise ValueError("Owner stopped missions before PR")
                pr=client.open_pull_request(owner,repo,checked["title"],
                    "Model-generated replacement. Owner approved submission only. Review and test before merging.",branch,"main")
                return {"url":pr["html_url"],"branch":branch}
        except (sqlite3.Error,OSError):
            raise ValueError("Mission state unavailable; PR stopped") from None

    def _chat(self, payload: dict) -> dict:
        if payload.get("approved") is not True:
            raise ValueError("Explicit read-only chat approval required")
        if set(payload) - {"approved", "message", "github_token"}:
            raise ValueError("Chat accepts only a message and existing GitHub authorization")
        message = required_text(payload, "message", 4000)
        validate_message(message)
        path = getattr(self.server, "mission_state_path", Path.home() / ".god-private" / "mission.sqlite")
        try:
            path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            with MissionStore(path) as store:
                if store.is_stopped():
                    return {"state": "blocked", "answer": "Owner stopped missions", "files": [], "model_calls": 0}
                return discover(self._read_client(payload), message)
        except (sqlite3.Error, OSError):
            raise ValueError("Mission state unavailable; chat stopped") from None

    def _audit(self, payload: dict) -> dict:
        if payload.get("approved") is not True:
            raise ValueError("Explicit audit approval required")
        goal = required_text(payload, "goal", 20)
        if goal not in CHECKS and goal != "all":
            raise ValueError("Unsupported audit goal")
        path = getattr(self.server, "mission_state_path", Path.home() / ".god-private" / "mission.sqlite")
        try:
            path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            with MissionStore(path) as store:
                if store.is_stopped():
                    return {"state": "blocked", "reason": "owner_stop", "checks": {}}
                client = self._read_client(payload)
                owner, repo = REPOSITORY.split("/")
                ref = client.request("GET", f"{client.repo_path(owner, repo)}/git/ref/heads/main")["object"]["sha"]
                return audit(store, client, uuid4().hex, ref, goal)
        except (sqlite3.Error, OSError):
            raise ValueError("Mission state unavailable; audit stopped") from None

    def _propose(self, payload: dict) -> dict:
        if payload.get("approved") is not True:
            raise ValueError("Explicit approval is required before creating a branch and pull request")
        client = self._client(payload)
        owner, repo = repository_name(required_text(payload, "repository", 200))
        path = validate_repo_path(required_text(payload, "path", 500))
        content = required_text(payload, "content", 200_000, allow_empty=True)
        title = required_text(payload, "title", 256)
        metadata = client.get_repository(owner, repo)
        base = metadata["default_branch"]
        ref = client.request(
            "GET",
            f"{client.repo_path(owner, repo)}/git/ref/heads/{quote(base, safe='/')}"
        )
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
        slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:40] or "change"
        branch = f"saw-agent/{stamp}-{slug}-{uuid4().hex[:8]}"
        client.create_branch(owner, repo, branch, ref["object"]["sha"])
        current_file = client.get_file(owner, repo, path, branch)
        client.put_file(
            owner,
            repo,
            path,
            content,
            branch,
            f"SAW agent: {title}",
            current_file["sha"] if current_file else None,
        )
        pr = client.open_pull_request(
            owner,
            repo,
            title,
            "Proposed by SAW_ALL_GOD local web app. Review the diff and checks before merging.",
            branch,
            base,
        )
        return {"url": pr["html_url"], "branch": branch}


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the SAW_ALL_GOD local or private Codespaces web dashboard")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument(
        "--remote",
        action="store_true",
        help="bind to all interfaces for a private GitHub Codespaces forwarded port",
    )
    parser.add_argument("--local-ai", action="store_true",
                        help="enable installed qwen3:4b conversational model on this computer only")
    parser.add_argument("--openai", action="store_true",
                        help="enable paid chat using server environment OPENAI_API_KEY")
    args = parser.parse_args()
    managed_key = os.environ.get("OPENAI_API_KEY", "") if args.openai else ""
    if args.openai and (not managed_key.strip() or len(managed_key)>10000):
        parser.error("--openai requires a configured server OPENAI_API_KEY")
    if args.local_ai and args.remote:
        parser.error("--local-ai is restricted to localhost")
    if not 1024 <= args.port <= 65535:
        parser.error("--port must be between 1024 and 65535")
    access_token = None
    host = "127.0.0.1"
    if args.remote:
        access_token = os.environ.get("SAW_WEB_ACCESS_TOKEN", "")
        if len(access_token) < 32:
            parser.error("--remote requires SAW_WEB_ACCESS_TOKEN with at least 32 characters")
        host = "0.0.0.0"
    server = ThreadingHTTPServer((host, args.port), AgentHandler)
    server.daemon_threads = True
    server.remote_access = args.remote
    server.local_ai_enabled = args.local_ai
    server.managed_openai_key = managed_key
    server.access_token = access_token
    print(f"SAW_ALL_GOD is listening at http://{host}:{args.port} (remote access: {args.remote})")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
