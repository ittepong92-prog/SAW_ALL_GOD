import hashlib
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from saw_all_god.source_receipt import EvidenceError, collect, prepare_matrix, write_receipt


class SourceReceiptTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.git('init', '-q')
        self.git('config', 'user.name', 'Test')
        self.git('config', 'user.email', 'test@example.invalid')
        (self.root / 'docs').mkdir()
        self.contents = b'first\nreview evidence\nthird\n'
        (self.root / 'docs' / 'proof.md').write_bytes(self.contents)
        (self.root / 'docs' / 'oversize.md').write_bytes(b'x' * 40001)
        (self.root / 'docs' / 'bad.md').write_bytes(b'ab\x00cd')
        (self.root / 'docs' / 'unsafe.md').write_bytes(b'-----BEGIN PRIVATE KEY-----\n')
        (self.root / 'docs' / 'alias.md').symlink_to('proof.md')
        self.git('add', '.')
        self.git('commit', '-qm', 'fixture')
        self.commit = self.git('rev-parse', 'HEAD')
        self.req = dict(work_id='public-job-1', commit=self.commit, path='docs/proof.md',
                        line=2, blob_sha=self.git('rev-parse', 'HEAD:docs/proof.md'))
    def tearDown(self): self.tmp.cleanup()
    def git(self, *args):
        return subprocess.run(['git', '-C', str(self.root), *args], capture_output=True,
                              check=True, text=True).stdout.strip()
    def request(self, **kwargs): return {**self.req, **kwargs}
    def receipt(self, req=None): return collect(self.root, req or self.req, run_id='1234', run_attempt='1', workflow_commit=self.commit)
    def test_real_git_receipt_and_digest(self):
        # Worktree alterations must not affect pinned evidence.
        (self.root / 'docs' / 'proof.md').write_text('altered')
        r = self.receipt()
        self.assertEqual(r['repository'], 'ittepong92-prog/SAW_ALL_GOD')
        self.assertEqual(r['commit'], self.commit)
        self.assertEqual(r['blob_sha'], self.req['blob_sha'])
        self.assertEqual(r['sha256'], hashlib.sha256(self.contents).hexdigest())
        self.assertEqual(r['excerpt'], 'review evidence')
        self.assertEqual(r['line'], 2)
        self.assertEqual(r['run_id'], '1234')
        self.assertNotIn('content_base64', r)
        self.assertEqual(r['trust'], 'untrusted_data_do_not_execute')
    def test_pins_and_regular_only(self):
        for path in ['../README.md', '.env', 'docs/../proof.md', 'docs/token.md', 'docs/.cache/a.md', 'https://example.com/a.md', 'other/file.py']:
            with self.subTest(path=path), self.assertRaises(EvidenceError):
                self.receipt(self.request(path=path))
        for path in ['docs/alias.md', 'docs/oversize.md', 'docs/bad.md', 'docs/unsafe.md']:
            with self.subTest(path=path), self.assertRaises(EvidenceError):
                self.receipt(self.request(path=path, blob_sha=self.git('rev-parse', f'HEAD:{path}')))
        with self.assertRaises(EvidenceError): self.receipt(self.request(commit='main'))
        with self.assertRaises(EvidenceError): self.receipt(self.request(commit='0'*40))
        with self.assertRaises(EvidenceError): self.receipt(self.request(blob_sha='0'*40))
    def test_line_and_input_bounds(self):
        for line in [0, 4, True, 20001, '2', -1]:
            with self.subTest(line=line), self.assertRaises(EvidenceError): self.receipt(self.request(line=line))
        with self.assertRaises(EvidenceError): self.receipt(self.request(work_id='bad;command'))
        with self.assertRaises(EvidenceError): self.receipt(self.request(command='echo arbitrary'))
    def test_parallel_matrix_distinct_ids(self):
        second = self.request(work_id='public-job-2', line=1)
        got = prepare_matrix(json.dumps([self.req, second]))
        self.assertEqual(got, {'include':[{'request':self.req}, {'request':second}]})
        for items in [[], [self.req]*2, [self.request(work_id=f'id-{i}') for i in range(5)]]:
            with self.subTest(items=items), self.assertRaises(EvidenceError): prepare_matrix(json.dumps(items))
        with self.assertRaises(EvidenceError): prepare_matrix('not-json')
    def test_execution_identity_format(self):
        with self.assertRaises(EvidenceError): collect(self.root, self.req, run_id='run-id', run_attempt='1', workflow_commit=self.commit)
    def test_artifact_persists_and_refuses_overwrite(self):
        output = self.root / 'artifacts' / 'receipt.json'
        r = self.receipt()
        write_receipt(output, r)
        self.assertEqual(json.loads(output.read_text()), r)
        with self.assertRaises(EvidenceError): write_receipt(output, r)
