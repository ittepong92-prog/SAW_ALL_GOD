"""Local trusted-host runtime; cloud adapters and scheduling are separate boundaries."""
import sqlite3
from dataclasses import dataclass
from uuid import uuid4

from .tool_router import READ_OPERATIONS, Request, ToolDenied, ToolRouter, _literal


class Store:
    """Owner-controlled SQLite file, not a multi-tenant or encrypted vault."""
    def __init__(self, path):
        self.db = sqlite3.connect(path, timeout=5)
        self.db.executescript('''
            CREATE TABLE IF NOT EXISTS controls (name TEXT PRIMARY KEY);
            CREATE TABLE IF NOT EXISTS audit (id INTEGER PRIMARY KEY, outcome TEXT NOT NULL,
                operation TEXT NOT NULL, tool TEXT NOT NULL, at TEXT DEFAULT CURRENT_TIMESTAMP);
            CREATE TABLE IF NOT EXISTS jobs (id TEXT PRIMARY KEY, idem TEXT UNIQUE NOT NULL,
                operation TEXT NOT NULL, resource TEXT NOT NULL, state TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS memory (scope TEXT NOT NULL, key TEXT NOT NULL,
                content TEXT NOT NULL, source TEXT NOT NULL, version INTEGER NOT NULL,
                PRIMARY KEY(scope, key));
        ''')

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()

    def close(self):
        self.db.close()

    def _control(self, name):
        return self.db.execute('SELECT 1 FROM controls WHERE name=?', (name,)).fetchone() is not None

    def _set_control(self, name):
        with self.db:
            self.db.execute('INSERT OR IGNORE INTO controls VALUES (?)', (name,))

    def stop(self):
        self._set_control('stop')

    def revoke(self, tool_id):
        if not _literal(tool_id):
            raise ValueError('Invalid tool identifier')
        self._set_control('revoke:' + tool_id)

    def is_stopped(self):
        return self._control('stop')

    def is_revoked(self, tool_id):
        return self._control('revoke:' + tool_id)

    def record(self, outcome, operation, tool=''):
        # Do not retain request resources, adapter output or exception messages.
        operation = operation if operation in READ_OPERATIONS else 'unsupported'
        with self.db:
            self.db.execute('INSERT INTO audit(outcome,operation,tool) VALUES (?,?,?)',
                            (outcome, operation, tool))

    def events(self):
        return self.db.execute('SELECT outcome,operation,tool FROM audit ORDER BY id').fetchall()

    def enqueue(self, request, idem):
        if request.operation not in READ_OPERATIONS or not _literal(request.resource) or not _literal(idem):
            raise ValueError('Invalid job')
        with self.db:
            self.db.execute('INSERT OR IGNORE INTO jobs VALUES (?,?,?,?,?)',
                            (uuid4().hex, idem, request.operation, request.resource, 'queued'))
            job, operation, resource = self.db.execute('SELECT id,operation,resource FROM jobs WHERE idem=?', (idem,)).fetchone()
            if (operation, resource) != (request.operation, request.resource):
                raise ValueError('Idempotency key reused for a different request')
        return job

    def claim(self):
        # Serialize claims across connections. Never automatically retry interrupted jobs.
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            if self.is_stopped():
                return None
            row = self.db.execute("SELECT id,operation,resource FROM jobs WHERE state='queued' ORDER BY rowid LIMIT 1").fetchone()
            if row is None:
                return None
            self.db.execute("UPDATE jobs SET state='running' WHERE id=?", (row[0],))
            return row[0], Request(row[1], row[2])

    def finish(self, job, outcome):
        if outcome not in {'succeeded', 'failed'}:
            raise ValueError('Invalid outcome')
        with self.db:
            changed = self.db.execute("UPDATE jobs SET state=? WHERE id=? AND state='running'", (outcome, job)).rowcount
            if changed != 1:
                raise ValueError('Job is not running')

    def job_state(self, job):
        row = self.db.execute('SELECT state FROM jobs WHERE id=?', (job,)).fetchone()
        return row[0] if row else None

    def save_memory(self, scope, key, content, source):
        if not all(_literal(v) for v in (scope, key, source)) or not isinstance(content, str) or len(content) > 50000:
            raise ValueError('Invalid memory record')
        with self.db:
            self.db.execute('''INSERT INTO memory VALUES (?,?,?,?,1)
                ON CONFLICT(scope,key) DO UPDATE SET content=excluded.content,
                source=excluded.source,version=memory.version+1''', (scope, key, content, source))

    def read_memory(self, scope, key):
        return self.db.execute('SELECT content,source,version FROM memory WHERE scope=? AND key=?', (scope, key)).fetchone()

    def learning_summary(self):
        # Observed outcomes only; never modifies policy or code.
        return dict(self.db.execute('SELECT outcome,count(*) FROM audit GROUP BY outcome'))


class Gateway:
    def __init__(self, store: Store, router: ToolRouter):
        self.store, self.router = store, router

    def execute(self, request: Request):
        try:
            if self.store.is_stopped():
                raise ToolDenied('Stopped by owner')
            capability = self.router.select(request)
            if self.store.is_revoked(capability.tool_id):
                raise ToolDenied('Revoked by owner')
        except ToolDenied:
            self.store.record('denied', request.operation)
            raise
        self.store.record('started', request.operation, capability.tool_id)
        try:
            result = self.router.execute(request)
        except Exception:
            self.store.record('failed', request.operation, capability.tool_id)
            raise
        self.store.record('succeeded', request.operation, capability.tool_id)
        return result


class Worker:
    """One bounded work iteration; caller supplies scheduling and trusted adapters."""
    def __init__(self, store: Store, gateway: Gateway):
        self.store, self.gateway = store, gateway

    def run_once(self):
        claimed = self.store.claim()
        if claimed is None:
            return None
        job, request = claimed
        try:
            self.gateway.execute(request)
        except Exception:
            self.store.finish(job, 'failed')
        else:
            self.store.finish(job, 'succeeded')
        return job


@dataclass(frozen=True)
class ModelOption:
    name: str
    task: str
    estimated_cost: int
    verified: bool = False


def choose_model(options, task, budget):
    if type(budget) is not int or budget < 0:
        raise ValueError('Invalid budget')
    eligible = [o for o in options if o.verified is True and o.task == task
                and _literal(o.name) and type(o.estimated_cost) is int
                and 0 <= o.estimated_cost <= budget]
    if not eligible:
        raise ToolDenied('No verified model within the supplied budget')
    return min(eligible, key=lambda o: (o.estimated_cost, o.name)).name


def github_metadata_adapter(client, repository):
    """Bind a trusted GitHubClient to one repository metadata read."""
    if not _literal(repository) or repository.count('/') != 1:
        raise ValueError('Expected one repository')
    owner, repo = repository.split('/')
    if not owner or not repo:
        raise ValueError('Expected owner/repository')

    def read(request):
        if request != Request('repo.read', repository):
            raise ToolDenied('GitHub scope mismatch')
        return client.get_repository(owner, repo)
    return read
