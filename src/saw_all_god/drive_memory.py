"""Scoped Google Drive memory. Credentials are supplied by the owner, never the model."""
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote, urlencode
from urllib.request import Request
from urllib.error import HTTPError, URLError
from uuid import uuid4

from .model import URL_OPENER, validate_memory

DRIVE = "https://www.googleapis.com/drive/v3"
SHEETS = "https://sheets.googleapis.com/v4/spreadsheets"
FOLDER = "application/vnd.google-apps.folder"
DOC = "application/vnd.google-apps.document"
SHEET = "application/vnd.google-apps.spreadsheet"
HEADER = ["id", "created_at_utc", "category", "note", "source"]
CATEGORIES = {"knowledge", "task", "decision", "lesson"}
ALLOWED_FOLDERS = {"00_IDENTITY_AND_RULES", "01_KNOWLEDGE", "02_TASK_STATE",
                   "03_DECISIONS_AND_LESSONS", "04_TOOLS_AND_CAPABILITIES", "05_AUDIT_AND_BACKUP"}
FIELDS = "id,name,mimeType,parents,trashed"
MAX_RESPONSE = 4_000_000


class DriveError(RuntimeError):
    pass


def identifier(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,200}", value):
        raise DriveError("Invalid Drive identifier")
    return value


def tokens(text):
    return set(re.findall(r"[\w\u0e00-\u0e7f]{2,}", text.casefold()))


def score(text, query):
    words = tokens(query)
    lower = text.casefold()
    return sum(1 for word in words if word in lower)


def service_token(path):
    """Use only a dedicated service account with the fixed Google token endpoint."""
    try:
        from google.oauth2 import service_account
        from google.auth.transport.requests import Request as AuthRequest
    except ImportError as exc:
        raise DriveError("Install the optional Google Drive authentication extra") from exc
    try:
        info = json.loads(Path(path).read_text(encoding="utf-8"))
        if info.get("type") != "service_account" or info.get("token_uri") != "https://oauth2.googleapis.com/token":
            raise ValueError("Invalid credential type")
        credentials = service_account.Credentials.from_service_account_info(
            info, scopes=["https://www.googleapis.com/auth/drive.readonly",
                          "https://www.googleapis.com/auth/spreadsheets"])
        credentials.refresh(AuthRequest())
        if not credentials.token:
            raise ValueError("Token unavailable")
        return credentials.token
    except Exception as exc:
        raise DriveError("Google service account authentication failed; check local configuration") from exc


class DriveMemory:
    def __init__(self, root_id, ledger_id, *, token_provider):
        self.root = identifier(root_id)
        self.ledger = identifier(ledger_id)
        self.token_provider = token_provider
        self._token = None

    @classmethod
    def from_env(cls):
        root = os.environ.get("GOD_DRIVE_ROOT_ID")
        ledger = os.environ.get("GOD_DRIVE_LEDGER_ID")
        key_path = os.environ.get("GOD_DRIVE_SERVICE_ACCOUNT_FILE")
        if not all((root, ledger, key_path)):
            raise DriveError("Drive memory is not configured on this machine")
        return cls(root, ledger, token_provider=lambda: service_token(key_path))

    def _request(self, method, url, body=None, *, text=False):
        if self._token is None:
            self._token = self.token_provider()
        request = Request(url, method=method, headers={
            "Authorization": "Bearer " + self._token,
            "Accept": "application/json" if not text else "text/plain",
            "Content-Type": "application/json",
        }, data=json.dumps(body, ensure_ascii=False).encode() if body is not None else None)
        try:
            with URL_OPENER.open(request, timeout=20) as response:
                raw = response.read(MAX_RESPONSE + 1)
            if len(raw) > MAX_RESPONSE:
                raise DriveError("Drive response exceeds the safe limit")
            return raw.decode("utf-8") if text else json.loads(raw)
        except HTTPError as exc:
            raise DriveError(f"Google API returned HTTP {exc.code}") from exc
        except (URLError, TimeoutError, UnicodeError, ValueError) as exc:
            raise DriveError("Could not read Google API response") from exc

    def _metadata(self, file_id):
        return self._request("GET", DRIVE + "/files/" + identifier(file_id) + "?" +
                             urlencode({"fields": FIELDS, "supportsAllDrives": "true"}))

    @staticmethod
    def _check(item, file_id, name, mime, parent=None):
        if (item.get("id") != file_id or item.get("name") != name or
                item.get("mimeType") != mime or item.get("trashed") is not False or
                (parent is not None and item.get("parents") != [parent])):
            raise DriveError("Drive resource is outside the configured memory scope")

    def verify(self):
        root = self._metadata(self.root)
        self._check(root, self.root, "GOD_MEMORY_CORE", FOLDER)
        ledger = self._metadata(self.ledger)
        parents = ledger.get("parents", [])
        if not isinstance(parents, list) or len(parents) != 1:
            raise DriveError("Memory ledger must have one approved parent")
        parent = identifier(parents[0])
        folder = self._metadata(parent)
        self._check(folder, parent, "01_KNOWLEDGE", FOLDER, self.root)
        self._check(ledger, self.ledger, "GOD_MEMORY_LEDGER", SHEET, parent)

    def _values(self):
        url = SHEETS + "/" + self.ledger + "/values/" + quote("Memory!A1:E1002", safe="") + "?valueRenderOption=UNFORMATTED_VALUE"
        rows = self._request("GET", url).get("values", [])
        if not rows or rows[0] != HEADER:
            raise DriveError("Memory ledger header is missing or invalid")
        if len(rows) > 1001:
            raise DriveError("Memory ledger has reached the 1000-note limit; owner review required")
        return rows

    def status(self):
        self.verify()
        rows = self._values()
        return {"connected": True, "notes": len(rows) - 1, "limit": 1000}

    def recall(self, question):
        if not isinstance(question, str) or not question.strip() or len(question) > 10000:
            raise ValueError("Invalid memory search")
        self.verify()
        ranked = []
        for row in self._values()[1:]:
            if len(row) != 5 or row[2] not in CATEGORIES or not isinstance(row[3], str):
                continue
            try:
                validate_memory([row[3]])
            except ValueError:
                continue
            rank = score(row[3], question)
            if rank:
                ranked.append((rank, str(row[1]), row[3]))
        return self._bounded([row[2] for row in sorted(ranked, reverse=True)])

    @staticmethod
    def _bounded(notes):
        result = []
        for note in notes:
            if len(result) >= 4:
                break
            try:
                validate_memory(result + [note])
            except ValueError:
                continue
            if note not in result:
                result.append(note)
        return result

    def remember(self, note, category="knowledge"):
        if category not in CATEGORIES:
            raise ValueError("Unknown memory category")
        validate_memory([note])
        self.verify()
        if len(self._values()) >= 1001:
            raise DriveError("Memory ledger is full")
        record_id = uuid4().hex
        row = [record_id, datetime.now(timezone.utc).isoformat(), category, note.strip(), "owner"]
        url = SHEETS + "/" + self.ledger + "/values/" + quote("Memory!A:E", safe="") + ":append?" + urlencode({
            "valueInputOption": "RAW", "insertDataOption": "INSERT_ROWS"})
        result = self._request("POST", url, {"values": [row]})
        if result.get("updates", {}).get("updatedRows") != 1:
            raise DriveError("Memory write could not be verified; check ledger before retry")
        return {"id": record_id, "saved": True}

    def _children(self, parent):
        query = "'" + identifier(parent) + "' in parents and trashed = false"
        result = self._request("GET", DRIVE + "/files?" + urlencode({
            "q": query, "fields": "nextPageToken,files(" + FIELDS + ")",
            "pageSize": 100, "supportsAllDrives": "true", "includeItemsFromAllDrives": "true"}))
        if result.get("nextPageToken"):
            raise DriveError("Folder exceeds the 100-item search limit; owner review required")
        return [item for item in result.get("files", []) if item.get("parents") == [parent] and item.get("trashed") is False]

    def recall_documents(self, question):
        """Search immediate children of six approved folders by document title only."""
        self.verify()
        folders = [item for item in self._children(self.root)
                   if item.get("name") in ALLOWED_FOLDERS and item.get("mimeType") == FOLDER]
        matches = []
        for folder in folders:
            folder_id = identifier(folder["id"])
            for item in self._children(folder_id):
                if item.get("mimeType") != DOC:
                    continue
                rank = score(item.get("name", ""), question)
                if rank:
                    matches.append((rank, folder_id, identifier(item["id"]), item["name"]))
        notes = []
        for _, folder_id, file_id, name in sorted(matches, reverse=True)[:2]:
            self._check(self._metadata(file_id), file_id, name, DOC, folder_id)
            folder = self._metadata(folder_id)
            if folder.get("name") not in ALLOWED_FOLDERS:
                raise DriveError("Document folder moved outside scope")
            self._check(folder, folder_id, folder["name"], FOLDER, self.root)
            text = self._request("GET", DRIVE + "/files/" + file_id + "/export?" +
                                 urlencode({"mimeType": "text/plain"}), text=True)
            snippet = ("Drive document: " + name + "\n" + text)[:2000]
            try:
                validate_memory([snippet])
            except ValueError:
                continue
            notes.append(snippet)
        return self._bounded(notes)
