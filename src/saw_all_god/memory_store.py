import base64
import json
import os
import sqlite3
import stat
import time
from contextlib import contextmanager
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from uuid import UUID


MAX_CIPHERTEXT_BYTES = 500_000
MAX_RECORD_JSON_BYTES = 700_000
TABLE_NAME = "saw_memory_vaults"


class MemoryStoreError(RuntimeError):
    pass


class NoRedirectHandler(HTTPRedirectHandler):
    def redirect_request(self, request, response, code, message, headers, new_url):
        return None


URL_OPENER = build_opener(NoRedirectHandler())


def _vault_id(value: str) -> str:
    if not isinstance(value, str):
        raise ValueError("Invalid memory vault ID")
    try:
        return str(UUID(value))
    except ValueError as exc:
        raise ValueError("Memory vault ID must be a UUID") from exc


def _validate_record(record: dict) -> dict:
    if not isinstance(record, dict) or type(record.get("version")) is not int or record["version"] != 1:
        raise ValueError("Invalid encrypted memory record")
    if not all(isinstance(record.get(key), str) for key in ("salt", "iv", "ciphertext")):
        raise ValueError("Invalid encrypted memory record")
    try:
        salt = base64.b64decode(record["salt"], validate=True)
        iv = base64.b64decode(record["iv"], validate=True)
        ciphertext = base64.b64decode(record["ciphertext"], validate=True)
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError("Invalid encrypted memory record") from exc
    if len(salt) != 16 or len(iv) != 12 or len(ciphertext) < 16 or len(ciphertext) > MAX_CIPHERTEXT_BYTES:
        raise ValueError("Invalid encrypted memory record size")
    return {"version": 1, "salt": record["salt"], "iv": record["iv"], "ciphertext": record["ciphertext"]}


def _database_path() -> Path:
    configured = os.environ.get("SAW_MEMORY_DB_PATH")
    if configured:
        return Path(configured).expanduser()
    data_home = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))
    return data_home / "saw-all-god" / "memory.sqlite3"


def _connect() -> sqlite3.Connection:
    path = _database_path()
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    descriptor = os.open(path, os.O_CREAT | os.O_RDWR, stat.S_IRUSR | stat.S_IWUSR)
    os.close(descriptor)
    os.chmod(path, stat.S_IRUSR | stat.S_IWUSR)
    connection = sqlite3.connect(path, timeout=10)
    connection.execute(
        "CREATE TABLE IF NOT EXISTS encrypted_vaults ("
        "vault_id TEXT PRIMARY KEY, updated_at INTEGER NOT NULL, record TEXT NOT NULL)"
    )
    return connection


@contextmanager
def _database():
    connection = _connect()
    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def _cloud_config() -> tuple[str, str] | None:
    base_url = os.environ.get("SAW_MEMORY_CLOUD_URL", "").rstrip("/")
    api_key = os.environ.get("SAW_MEMORY_CLOUD_KEY", "")
    if not base_url and not api_key:
        return None
    if not base_url or not api_key:
        raise MemoryStoreError("Set both SAW_MEMORY_CLOUD_URL and SAW_MEMORY_CLOUD_KEY to enable cloud backup")
    try:
        parsed = urlsplit(base_url)
    except ValueError as exc:
        raise MemoryStoreError("SAW_MEMORY_CLOUD_URL is invalid") from exc
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or parsed.username
        or parsed.password
        or parsed.query
        or parsed.fragment
        or parsed.path not in ("", "/")
    ):
        raise MemoryStoreError("SAW_MEMORY_CLOUD_URL must be an HTTPS project URL without a path or credentials")
    return base_url, api_key


def _cloud_request(method: str, url: str, api_key: str, payload: dict | None = None):
    body = json.dumps(payload).encode("utf-8") if payload is not None else None
    request = Request(
        url,
        data=body,
        method=method,
        headers={
            "apikey": api_key,
            "Authorization": f"Bearer {api_key}",
            "Accept": "application/json",
            **({"Content-Type": "application/json", "Prefer": "resolution=merge-duplicates,return=minimal"} if body else {}),
        },
    )
    try:
        with URL_OPENER.open(request, timeout=15) as response:
            raw = response.read(MAX_RECORD_JSON_BYTES + 100_000)
    except HTTPError as exc:
        raise MemoryStoreError(f"Cloud memory service returned HTTP {exc.code}") from exc
    except TimeoutError as exc:
        raise MemoryStoreError("Cloud memory service request timed out") from exc
    except URLError as exc:
        raise MemoryStoreError(f"Could not reach cloud memory service: {exc.reason}") from exc
    if not raw:
        return None
    try:
        return json.loads(raw)
    except json.JSONDecodeError as exc:
        raise MemoryStoreError("Cloud memory service returned invalid JSON") from exc


def _cloud_load(vault_id: str, base_url: str, api_key: str):
    query = urlencode({"select": "vault_id,updated_at,record", "vault_id": f"eq.{vault_id}", "limit": "1"})
    result = _cloud_request(
        "GET",
        f"{base_url}/rest/v1/{TABLE_NAME}?{query}",
        api_key,
    )
    if not isinstance(result, list):
        raise MemoryStoreError("Cloud memory service returned an unexpected response")
    if not result:
        return None
    row = result[0]
    if not isinstance(row, dict) or row.get("vault_id") != vault_id:
        raise MemoryStoreError("Cloud memory service returned an unexpected record")
    try:
        updated_at = int(row["updated_at"])
        if updated_at < 0:
            raise ValueError("Negative timestamp")
        record = _validate_record(row["record"])
    except (KeyError, TypeError, ValueError) as exc:
        raise MemoryStoreError("Cloud memory service returned an invalid record") from exc
    return updated_at, record


def _cloud_save(vault_id: str, updated_at: int, record: dict, base_url: str, api_key: str) -> None:
    query = urlencode({"on_conflict": "vault_id"})
    _cloud_request(
        "POST",
        f"{base_url}/rest/v1/{TABLE_NAME}?{query}",
        api_key,
        {"vault_id": vault_id, "updated_at": updated_at, "record": record},
    )


def load_vault(value: str) -> tuple[dict | None, bool]:
    vault_id = _vault_id(value)
    try:
        with _database() as connection:
            row = connection.execute(
                "SELECT updated_at, record FROM encrypted_vaults WHERE vault_id = ?", (vault_id,)
            ).fetchone()
    except (OSError, sqlite3.Error) as exc:
        raise MemoryStoreError("Could not read the local encrypted memory database") from exc
    local = None
    if row:
        try:
            local = int(row[0]), _validate_record(json.loads(row[1]))
        except (TypeError, ValueError, json.JSONDecodeError) as exc:
            raise MemoryStoreError("Local encrypted memory record is invalid") from exc

    cloud = _cloud_config()
    if cloud is None:
        return (local[1] if local else None), False

    base_url, api_key = cloud
    remote = _cloud_load(vault_id, base_url, api_key)
    if remote and (local is None or remote[0] > local[0]):
        try:
            with _database() as connection:
                connection.execute(
                    "INSERT INTO encrypted_vaults (vault_id, updated_at, record) VALUES (?, ?, ?) "
                    "ON CONFLICT(vault_id) DO UPDATE SET updated_at=excluded.updated_at, record=excluded.record",
                    (vault_id, remote[0], json.dumps(remote[1])),
                )
        except (OSError, sqlite3.Error) as exc:
            raise MemoryStoreError("Could not save the cloud vault to the local encrypted memory database") from exc
        return remote[1], True
    if local and (remote is None or local[0] > remote[0]):
        _cloud_save(vault_id, local[0], local[1], base_url, api_key)
    return (local[1] if local else None), True


def save_vault(value: str, record: dict) -> bool:
    vault_id = _vault_id(value)
    safe_record = _validate_record(record)
    serialized = json.dumps(safe_record, separators=(",", ":"))
    if len(serialized.encode("utf-8")) > MAX_RECORD_JSON_BYTES:
        raise ValueError("Encrypted memory record is too large")
    try:
        with _database() as connection:
            row = connection.execute(
                "SELECT updated_at FROM encrypted_vaults WHERE vault_id = ?", (vault_id,)
            ).fetchone()
            updated_at = max(
                time.time_ns() // 1_000_000,
                int(row[0]) + 1 if row else 0,
            )
            connection.execute(
                "INSERT INTO encrypted_vaults (vault_id, updated_at, record) VALUES (?, ?, ?) "
                "ON CONFLICT(vault_id) DO UPDATE SET updated_at=excluded.updated_at, record=excluded.record",
                (vault_id, updated_at, serialized),
            )
    except (OSError, sqlite3.Error) as exc:
        raise MemoryStoreError("Could not save the local encrypted memory database") from exc
    cloud = _cloud_config()
    if cloud is None:
        return False
    _cloud_save(vault_id, updated_at, safe_record, *cloud)
    return True
