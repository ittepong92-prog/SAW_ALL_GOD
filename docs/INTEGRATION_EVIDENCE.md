# Integration branch evidence

Branch: `integration/god-core`

Base: `main` at `206519981e98f4fc12aa3885002f4f5079ece023`

The branch composes the requested open pull requests by cherry-picking their
commits; it does not merge or modify those pull requests:

| PR | Inspected head |
| --- | --- |
| #1 | `49c88bf291cd523700035b0e51734e6d63607bca` |
| #2 | `5add7aaf79e05381e01cd249cbf06b007288d382` |
| #3 | `5529a3dd1e0a8bced2e0ca058b16f1b59a7340d3` |
| #4 | `5999a5da69b04025881378c668b2c857ff43703d` |
| #5 | `2b79cdfe534f7292b05070e403a0bf0b47c27280` |
| #6 | `099bbf47d44d80916f1ee10cf4c9fafc6ae2a86b` |
| #8 | `4424d4b32265196a1ee7540f0b7b6d34004d5925` |

Integration change: extracted scoped SQLite memory records to
`SQLiteMemoryCore`; `Store.save_memory` and `Store.read_memory` preserve their
existing interface and return shape. Added focused checks for provenance,
versioning, scope isolation, invalid input, and size limits. Architecture and
memory trust boundaries are documented in `GOD_ARCHITECTURE.md` and
`GOD_MEMORY_CORE.md`.

Validation:

```text
PYTHONPATH=src python -m unittest discover -s tests -v
Ran 64 tests — OK
git diff --check — passed
```

Tests use local temporary SQLite databases and synthetic adapters. No live
provider, paid request, repository write from the runtime, full cross-platform
adapter, authenticated owner workflow, merge, or deployment was exercised.
Owner review remains required.
