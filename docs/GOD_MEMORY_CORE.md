# GOD Memory Core

Status: local trusted-host component, not a shared or cloud memory service.

`saw_all_god.memory_core.SQLiteMemoryCore` stores a record by exact `(scope, key)`
in the owner's SQLite database. Each record contains content, source provenance,
and a monotonically increasing version. `Store.save_memory` and
`Store.read_memory` remain compatibility entry points. The existing browser
vault remains separate: it encrypts question/answer history and does not
automatically supply it to model requests.

## Trust and limits

- The caller must be trusted host code. A scope is a namespace, not tenant
  authentication or an authorization check.
- Content is untrusted data. It cannot change identity, governance, permissions,
  tool plans, or executable code.
- The database is local and is not encrypted by this module. The owner must
  choose and protect its storage path. No cloud adapter, cross-session recall,
  retention policy, backup/restore flow, or owner-authenticated memory API is
  implemented here.
- Reads and writes are explicit; tool output is not saved automatically.
- Records do not contain credentials or private storage locators.

Future adapters must preserve the record contract and enforce identity,
authorization, tenant isolation, provenance, retention, and revocation at the
trusted boundary. Provider portability is not permission portability.
