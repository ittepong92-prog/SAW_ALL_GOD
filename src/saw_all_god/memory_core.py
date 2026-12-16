"""Local, scoped memory records for the trusted host runtime."""
from dataclasses import dataclass
import sqlite3

from .tool_router import _literal


@dataclass(frozen=True)
class MemoryRecord:
    scope: str
    key: str
    content: str
    source: str
    version: int


class SQLiteMemoryCore:
    """Namespaced local records; scopes are not authentication or encryption."""

    def __init__(self, db: sqlite3.Connection):
        self.db = db
        self.db.execute('''CREATE TABLE IF NOT EXISTS memory (
            scope TEXT NOT NULL, key TEXT NOT NULL, content TEXT NOT NULL,
            source TEXT NOT NULL, version INTEGER NOT NULL,
            PRIMARY KEY(scope, key))''')

    def save(self, scope: str, key: str, content: str, source: str, *,
             max_records: int | None = None) -> None:
        if (not all(_literal(value) for value in (scope, key, source))
                or not isinstance(content, str) or len(content) > 50000):
            raise ValueError('Invalid memory record')
        if max_records is not None and (type(max_records) is not int or not 1 <= max_records <= 1_000_000):
            raise ValueError('Invalid memory capacity')
        # One SQLite write statement checks capacity and inserts atomically.
        # Existing keys remain updatable even when the scope is full.
        with self.db:
            result = self.db.execute("""INSERT INTO memory (scope,key,content,source,version)
                SELECT ?,?,?,?,1
                WHERE ? IS NULL
                   OR EXISTS (SELECT 1 FROM memory WHERE scope=? AND key=?)
                   OR (SELECT COUNT(*) FROM memory WHERE scope=?) < ?
                ON CONFLICT(scope,key) DO UPDATE SET content=excluded.content,
                source=excluded.source,version=memory.version+1""",
                (scope, key, content, source, max_records, scope, key, scope, max_records))
            if result.rowcount != 1:
                raise ValueError('Local evidence limit reached; no record changed')

    def read(self, scope: str, key: str) -> MemoryRecord | None:
        if not all(_literal(value) for value in (scope, key)):
            raise ValueError('Invalid memory lookup')
        row = self.db.execute(
            'SELECT content,source,version FROM memory WHERE scope=? AND key=?',
            (scope, key),
        ).fetchone()
        if row is None:
            return None
        return MemoryRecord(scope, key, row[0], row[1], row[2])
