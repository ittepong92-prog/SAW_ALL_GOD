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

    def save(self, scope: str, key: str, content: str, source: str) -> None:
        if (not all(_literal(value) for value in (scope, key, source))
                or not isinstance(content, str) or len(content) > 50000):
            raise ValueError('Invalid memory record')
        with self.db:
            self.db.execute('''INSERT INTO memory VALUES (?,?,?,?,1)
                ON CONFLICT(scope,key) DO UPDATE SET content=excluded.content,
                source=excluded.source,version=memory.version+1''',
                            (scope, key, content, source))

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
