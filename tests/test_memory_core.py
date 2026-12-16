import sqlite3
import unittest

from saw_all_god.memory_core import MemoryRecord, SQLiteMemoryCore


class MemoryCoreTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)
        self.memory = SQLiteMemoryCore(self.db)

    def test_scoped_record_preserves_provenance_and_versions_updates(self):
        self.memory.save('project-a', 'note', 'first', 'owner-note')
        self.memory.save('project-a', 'note', 'revised', 'owner-review')
        self.assertEqual(
            self.memory.read('project-a', 'note'),
            MemoryRecord('project-a', 'note', 'revised', 'owner-review', 2),
        )
        self.assertIsNone(self.memory.read('project-b', 'note'))

    def test_rejects_invalid_record_without_changing_existing_value(self):
        self.memory.save('project-a', 'note', 'trusted', 'owner-note')
        with self.assertRaises(ValueError):
            self.memory.save('project-a', 'note', 'replacement', 'bad\nsource')
        self.assertEqual(
            self.memory.read('project-a', 'note'),
            MemoryRecord('project-a', 'note', 'trusted', 'owner-note', 1),
        )

    def test_rejects_oversized_content(self):
        with self.assertRaises(ValueError):
            self.memory.save('project-a', 'note', 'x' * 50001, 'owner-note')


    def test_read_rejects_invalid_scope(self):
        for scope in ('', '*', ' project-a', 'bad\nscope', None, 123, []):
            with self.subTest(scope=scope), self.assertRaises(ValueError):
                self.memory.read(scope, 'note')

    def test_read_rejects_invalid_key(self):
        for key in ('', '?', 'note ', 'bad\x00key', None, 123, {}):
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.memory.read('project-a', key)

    def test_read_does_not_coerce_numeric_scope(self):
        self.memory.save('123', 'note', 'content', 'owner-note')
        with self.assertRaises(ValueError):
            self.memory.read(123, 'note')
        self.assertEqual(self.memory.read('123', 'note').content, 'content')


if __name__ == '__main__':
    unittest.main()
