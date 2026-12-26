import tempfile
import subprocess
import unittest
from pathlib import Path
from saw_all_god.team_desk import Desk, retrieve, retrieve_committed, owner_for, profiles

class DeskTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root/'docs').mkdir()
        (self.root/'docs'/'memory.md').write_text('Memory retrieval uses source evidence.\nCheckpoint continuity.\n')
        (self.root/'docs'/'other.md').write_text('Image generation workflow.\n')
        self.db = self.root/'team.sqlite'
    def tearDown(self): self.tmp.cleanup()
    def test_rank_and_scope(self):
        (self.root/'docs'/'secret.md').write_text('memory credential')
        (self.root/'docs'/'link.md').symlink_to(self.root/'docs'/'memory.md')
        out = retrieve(self.root,'memory retrieval')
        self.assertEqual([x['path'] for x in out], ['docs/memory.md'])
        self.assertEqual(len(out[0]['sha256']),64)
        self.assertEqual(out[0]['trust'],'untrusted_source')
    def test_committed_source_excludes_untracked_and_worktree_changes(self):
        def git(*args):
            subprocess.run(['git','-C',str(self.root),*args],check=True,capture_output=True)
        git('init'); git('add','docs'); git('-c','user.name=Test','-c','user.email=test@example.invalid','commit','-m','fixture')
        (self.root/'docs'/'memory.md').write_text('private uncommitted alteration')
        (self.root/'docs'/'untracked.md').write_text('memory private untracked')
        out=retrieve_committed(self.root,'memory')
        self.assertEqual([x['path'] for x in out],['docs/memory.md'])
        self.assertIn('Memory retrieval',out[0]['excerpt'])
        self.assertEqual(len(out[0]['commit']),40)
        with Desk(self.db) as desk:
            t=desk.create('research','memory')
            self.assertEqual(desk.run(t['id'],self.root,committed=True)['artifact']['scope'],'git_commit')
    def test_unavailable_checkout_blocks(self):
        with Desk(self.db) as desk:
            t=desk.create('research','memory')
            result=desk.run(t['id'],self.root,committed=True)
            self.assertEqual(result['status'],'blocked')
            self.assertIsNone(result['artifact'])
    def test_owner(self):
        self.assertEqual(owner_for('docs/memory.md'),'librarian')
        self.assertEqual(owner_for('tests/test_x.py'),'verifier')
        self.assertEqual(owner_for('src/saw_all_god/web/app.js'),'developer')
        with self.assertRaises(ValueError): owner_for('../x')
        self.assertEqual(len(profiles()),5)
    def test_evidence_and_reopen(self):
        with Desk(self.db) as desk:
            task=desk.create('research','memory retrieval')
            result=desk.run(task['id'],self.root)
            self.assertEqual(result['status'],'complete')
            self.assertTrue(result['artifact']['matches'])
            self.assertEqual(result['artifact']['model_calls'],0)
            self.assertEqual(desk.run(task['id'],self.root),result)
        with Desk(self.db) as desk:
            self.assertEqual(desk.get(task['id']),result)
            self.assertEqual(len(desk.events(task['id'])),2)
    def test_no_match_no_fake_complete_no_loop(self):
        with Desk(self.db) as desk:
            task=desk.create('research','unmatched123')
            result=desk.run(task['id'],self.root)
            self.assertEqual(result['status'],'blocked')
            self.assertFalse(result['artifact']['matches'])
            self.assertEqual(desk.run(task['id'],self.root),result)
            self.assertEqual(len(desk.events(task['id'])),2)
    def test_preflight_and_ideas(self):
        with Desk(self.db) as desk:
            task=desk.create('development','implement voice',path='src/voice.py')
            self.assertEqual(task['status'],'awaiting_client')
            self.assertEqual(task['owner'],'developer')
            self.assertEqual(desk.run(task['id'],self.root),task)
            idea=desk.idea('Voice experiment','https://example.com/demo','audio')
            self.assertEqual(idea['status'],'proposed')
            self.assertFalse(idea['installed'])
            self.assertEqual(desk.snapshot()['ideas'][0],idea)
            with self.assertRaises(ValueError): desk.idea('x','file:///tmp/x','audio')
    def test_comment_identity_and_limits(self):
        with Desk(self.db) as desk:
            self.assertEqual(desk.comment('Need an audio demo')['author'],'owner')
            self.assertEqual(desk.snapshot()['comments'][0]['text'],'Need an audio demo')
            with self.assertRaises(ValueError): desk.comment('x'*2001)
            with self.assertRaises(ValueError): desk.create('execution','run arbitrary shell')
    def test_no_secret_path(self):
        with Desk(self.db) as desk:
            with self.assertRaises(ValueError): desk.create('development','fix',path='.env')
            with self.assertRaises(ValueError): desk.create('development','fix',path='docs/secret.md')
if __name__=='__main__': unittest.main()
