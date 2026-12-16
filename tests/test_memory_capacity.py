import sqlite3
from contextlib import closing
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from saw_all_god.memory_core import SQLiteMemoryCore


class MemoryCapacityTests(unittest.TestCase):
    def test_limit_allows_update_and_separate_scope(self):
        with closing(sqlite3.connect(":memory:")) as db:
            m=SQLiteMemoryCore(db)
            m.save("docs","a","one","source",max_records=1)
            with self.assertRaises(ValueError):
                m.save("docs","b","two","source",max_records=1)
            m.save("docs","a","updated","source",max_records=1)
            m.save("other","b","two","source",max_records=1)
            self.assertIsNone(m.read("docs","b"))
            self.assertEqual(m.read("docs","a").version,2)
            self.assertEqual(m.read("other","b").content,"two")
    def test_invalid_limits_do_not_write(self):
        with closing(sqlite3.connect(":memory:")) as db:
            m=SQLiteMemoryCore(db)
            for n in (0,-1,True,1.5,"1"):
                with self.subTest(n=n), self.assertRaises(ValueError):
                    m.save("docs","a","one","source",max_records=n)
            self.assertIsNone(m.read("docs","a"))
    def test_two_connections_cannot_exceed_limit(self):
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/"memory.sqlite"
            db=sqlite3.connect(path)
            SQLiteMemoryCore(db)
            db.close()
            barrier=threading.Barrier(2)
            def writer(key):
                db=sqlite3.connect(path,timeout=5)
                try:
                    m=SQLiteMemoryCore(db)
                    barrier.wait(timeout=5)
                    try:
                        m.save("docs",key,"value","source",max_records=1)
                        return True
                    except ValueError:
                        return False
                finally:
                    db.close()
            with ThreadPoolExecutor(max_workers=2) as pool:
                outcomes=list(pool.map(writer,("a","b")))
            self.assertEqual(sorted(outcomes),[False,True])
            db=sqlite3.connect(path)
            try:
                self.assertEqual(db.execute("SELECT COUNT(*) FROM memory WHERE scope='docs'").fetchone()[0],1)
            finally:
                db.close()
