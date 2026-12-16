"""Read-only chat discovery, deliberately scoped to the owner's GOD repo."""
import re
from pathlib import PurePosixPath

from .awakening import blob_sha
from .mission import REPOSITORY
from .paths import validate_repo_path

MAX_FILES = 3
MAX_FILE_BYTES = 20000
TOPICS = {
    "memory": ("memory", "vault", "ความจำ", "ห้องเก็บคีย์", "บันทึกคีย์"),
    "model": ("model", "โมเดล", "openai", "api key"),
    "github_api": ("github", "กิตฮับ", "เชื่อมต่อ", "repository"),
    "mission": ("mission", "budget", "งบ", "ภารกิจ", "อัตโนมัติ"),
    "webapp": ("webapp", "เว็บ", "หน้า", "server", "แชท"),
    "test": ("test", "ทดสอบ", "เทส"),
    "readme": ("readme", "overview", "ภาพรวม", "สรุปโครงการ", "โครงสร้าง"),
}
SENSITIVE = re.compile(r"(?i)(secret|credential|password|private[_-]?key|\.env|\.pem|\.pfx|\.sqlite|\.db)")
WRITE = re.compile(r"(?i)(แก้ไข|เขียนโค้ด|ลบไฟล์|สร้าง\s*(?:branch|pr|ไฟล์)|\b(?:delete|deploy|merge|push|modify|rewrite|commit)\b)")
REPO_MENTION = re.compile(r"(?i)\bittepong92-prog/([A-Za-z0-9_.-]+)")

def validate_message(message, *, draft=False):
    if any(name.lower() != REPOSITORY.split("/")[1].lower()
           for name in REPO_MENTION.findall(message)):
        raise ValueError("Chat scope is SAW_ALL_GOD only; other repositories require separate authorization")
    if not draft and WRITE.search(message):
        raise ValueError("Chat is read-only; use the reviewed PR workflow for changes")


def safe_entry(entry):
    path = entry.get("path", "")
    if not isinstance(path, str) or SENSITIVE.search(path):
        return False
    try:
        validate_repo_path(path)
    except ValueError:
        return False
    return (entry.get("type") == "blob" and entry.get("mode") == "100644"
            and type(entry.get("size")) is int and 0 <= entry["size"] <= MAX_FILE_BYTES
            and (path.startswith(("src/", "tests/", "docs/", ".github/workflows/"))
                 or path in ("README.md", "AGENT_PROFILE.md", "AGENTS.md", "pyproject.toml"))
            and PurePosixPath(path).suffix.lower() in (".py", ".md", ".js", ".html", ".css", ".yml", ".yaml", ".toml"))

def score(path, message):
    p, q = path.lower(), message.lower()
    if p in q:
        return 100
    stem = PurePosixPath(p).stem
    if len(stem) >= 3 and re.search(r"(?<![a-z0-9_])" + re.escape(stem) + r"(?![a-z0-9_])", q):
        return 80
    return sum(20 for topic, words in TOPICS.items() if topic in p and any(w in q for w in words))

def discover(client, message, *, draft=False):
    validate_message(message, draft=draft)
    owner, repo = REPOSITORY.split("/")
    base = client.repo_path(owner, repo)
    commit = client.request("GET", f"{base}/git/ref/heads/main")["object"]["sha"]
    if not isinstance(commit, str) or not re.fullmatch(r"[a-f0-9]{40}", commit):
        raise ValueError("Invalid commit")
    inventory = client.request("GET", f"{base}/git/trees/{commit}?recursive=1")
    tree = inventory.get("tree")
    if inventory.get("truncated") is not False or not isinstance(tree, list) or len(tree) > 10000:
        raise ValueError("Repository inventory incomplete or too large")
    ranked = sorted((e for e in tree if safe_entry(e) and score(e["path"], message)),
                    key=lambda e: (-score(e["path"], message), e["path"]))[:1 if draft else MAX_FILES]
    files = []
    for entry in ranked:
        path = entry["path"]
        content, sha = client.read_file(owner, repo, path, commit)
        if sha != entry.get("sha") or blob_sha(content) != sha or len(content.encode("utf-8")) > MAX_FILE_BYTES:
            raise ValueError("Repository file integrity or size check failed")
        files.append({"path": path, "sha": sha, "excerpt": content if draft else content[:1200]})
    answer = ("Matched source excerpts (not an AI-generated analysis):\n" +
              "\n\n".join(f["path"] + "\n" + f["excerpt"] for f in files)
              if files else "No relevant supported file found. Try a topic or a file name in GOD.")
    return {"state": "succeeded" if files else "no_match", "repository": REPOSITORY,
            "commit": commit, "files": files, "answer": answer, "model_calls": 0}
