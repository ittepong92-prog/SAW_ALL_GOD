"""Read-only GitHub Twin: one receipt from one pinned, public Git blob.

No source is checked out or executed, no provider is contacted, and no
repository/NEXUS credentials are necessary. Run metadata is corroboration,
not a substitute for independently checking the GitHub run and source blob.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

REPOSITORY = 'ittepong92-prog/SAW_ALL_GOD'
ORIGIN = 'https://github.com/' + REPOSITORY
MAX_BYTES = 40_000
MAX_TASKS = 4
MAX_LINE = 20_000
SHA = re.compile(r'[0-9a-f]{40}\Z')
WORK_ID = re.compile(r'[a-z0-9][a-z0-9-]{0,62}\Z')
NUMBER = re.compile(r'[1-9][0-9]{0,19}\Z')
SECRET_PATH = re.compile(r'token|secret|credential|private_key|\.env', re.I)
SECRET_TEXT = re.compile(
    r'sk-[A-Za-z0-9_-]{12,}|(?:gh[pousr]_|github_pat_)[A-Za-z0-9_]{16,}|'
    r'-----BEGIN [A-Z ]*PRIVATE KEY-----|(?:bearer\s+)[A-Za-z0-9._-]{12,}', re.I
)


class EvidenceError(ValueError):
    """No result is persisted when evidence cannot be verified."""


def valid_sha(value):
    return isinstance(value, str) and SHA.fullmatch(value) is not None


def public_path(p):
    return (
        isinstance(p, str)
        and 0 < len(p) <= 220
        and re.fullmatch(r'[A-Za-z0-9_./-]+', p) is not None
        and not any(not x or x in ('.', '..') or x.startswith('.') for x in p.split('/'))
        and not SECRET_PATH.search(p)
        and (p in ('README.md', 'AGENT_PROFILE.md', 'MISSION.md')
             or p.startswith(('docs/', 'src/saw_all_god/', 'tests/')))
        and p.endswith(('.md', '.py', '.js', '.html', '.css', '.toml', '.txt', '.cjs'))
    )


def validate_request(value):
    if (not isinstance(value, dict) or set(value) != {'work_id', 'commit', 'path', 'line', 'blob_sha'}
        or not isinstance(value['work_id'], str) or not WORK_ID.fullmatch(value['work_id'])
        or not valid_sha(value['commit']) or not valid_sha(value['blob_sha'])
        or not public_path(value['path']) or type(value['line']) is not int
        or not 1 <= value['line'] <= MAX_LINE):
        raise EvidenceError('invalid_public_source_request')
    return value.copy()


def prepare_matrix(raw):
    if not isinstance(raw, str) or not 1 <= len(raw) <= 4096:
        raise EvidenceError('invalid_request_batch')
    try:
        values = json.loads(raw)
    except (ValueError, RecursionError):
        raise EvidenceError('invalid_request_batch') from None
    if not isinstance(values, list) or not 1 <= len(values) <= MAX_TASKS:
        raise EvidenceError('invalid_request_batch')
    tasks = [validate_request(task) for task in values]
    if len({x['work_id'] for x in tasks}) != len(tasks):
        raise EvidenceError('duplicate_work_id')
    return {'include': [{'request': task} for task in tasks]}


def _git(root, *args, timeout=8):
    # Fixed command + argv, no shell; suppress all upstream text on failure.
    try:
        return subprocess.run(
            ['git', '--no-replace-objects', '--literal-pathspecs', '-C', str(root), *args],
            capture_output=True, check=True, timeout=timeout
        ).stdout
    except (OSError, subprocess.SubprocessError):
        raise EvidenceError('git_object_unavailable') from None


def collect(root, request, *, run_id, run_attempt, workflow_commit):
    request = validate_request(request)
    if (not isinstance(run_id, str) or not NUMBER.fullmatch(run_id)
        or not isinstance(run_attempt, str) or not NUMBER.fullmatch(run_attempt)
        or not valid_sha(workflow_commit)):
        raise EvidenceError('invalid_run_identity')

    commit = request['commit']
    resolved = _git(root, 'rev-parse', '--verify', commit + '^{commit}').strip()
    if resolved != commit.encode('ascii'):
        raise EvidenceError('unexpected_commit')
    raw_listing = _git(root, 'ls-tree', '-z', commit, '--', request['path'])
    entries = raw_listing.split(b'\0')
    if len(entries) != 2 or entries[-1] != b'':
        raise EvidenceError('source_not_regular_blob')
    try:
        meta, path = entries[0].split(b'\t', 1)
        mode, object_kind, object_sha = meta.decode('ascii').split()
    except (ValueError, UnicodeDecodeError):
        raise EvidenceError('source_not_regular_blob') from None
    if (mode not in ('100644', '100755') or object_kind != 'blob'
        or path != request['path'].encode('ascii') or object_sha != request['blob_sha']):
        raise EvidenceError('source_pin_mismatch')
    raw_size = _git(root, 'cat-file', '-s', object_sha).strip()
    if not raw_size.isdigit() or not 1 <= int(raw_size) <= MAX_BYTES:
        raise EvidenceError('source_size_rejected')
    source = _git(root, 'cat-file', 'blob', object_sha)
    if len(source) != int(raw_size):
        raise EvidenceError('source_size_mismatch')
    computed_blob = hashlib.sha1(b'blob ' + str(len(source)).encode('ascii') + b'\0' + source).hexdigest()
    if computed_blob != object_sha:
        raise EvidenceError('source_digest_mismatch')
    try:
        text = source.decode('utf-8', errors='strict')
    except UnicodeError:
        raise EvidenceError('source_encoding_rejected') from None
    if '\0' in text or SECRET_TEXT.search(text):
        raise EvidenceError('sensitive_or_binary_source_rejected')
    lines = text.split('\n')
    if text.endswith('\n'):
        lines.pop()
    if request['line'] > len(lines):
        raise EvidenceError('source_line_missing')
    excerpt = lines[request['line'] - 1].removesuffix('\r')[:500]
    # Do not promote arbitrary content to instructions or emit it in logs.
    return {
        'schema_version': 'source_evidence_v1',
        'work_id': request['work_id'],
        'repository': REPOSITORY,
        'commit': commit,
        'path': request['path'],
        'blob_sha': object_sha,
        'line': request['line'],
        'sha256': hashlib.sha256(source).hexdigest(),
        'excerpt': excerpt,
        'run_id': run_id,
        'run_attempt': int(run_attempt),
        'workflow_commit': workflow_commit,
        'executor_kind': 'github_actions_deterministic',
        'verification': 'git_commit_path_blob_digest_match',
        'paid_calls': 0,
        'trust': 'untrusted_data_do_not_execute',
    }


def write_receipt(output, result):
    # Each isolated matrix worker publishes exactly one immutable file.
    output = Path(output)
    try:
        output.parent.mkdir(parents=True, exist_ok=True)
        with output.open('x', encoding='utf-8', newline='\n') as stream:
            json.dump(result, stream, ensure_ascii=False, sort_keys=True, separators=(',', ':'))
            stream.write('\n')
    except OSError:
        raise EvidenceError('artifact_write_failed') from None


def _identity():
    if (os.environ.get('GITHUB_REPOSITORY') != REPOSITORY
        or os.environ.get('GITHUB_REF') != 'refs/heads/main'
        or os.environ.get('GITHUB_EVENT_NAME') != 'workflow_dispatch'):
        raise EvidenceError('unexpected_workflow_context')
    return {
        'run_id': os.environ.get('GITHUB_RUN_ID', ''),
        'run_attempt': os.environ.get('GITHUB_RUN_ATTEMPT', ''),
        'workflow_commit': os.environ.get('GITHUB_SHA', ''),
    }


def _collect_from_actions():
    identity = _identity()
    try:
        request = validate_request(json.loads(os.environ.get('SOURCE_REQUEST_JSON', '')))
    except (ValueError, RecursionError):
        raise EvidenceError('invalid_public_source_request') from None
    root = Path.cwd()
    workflow_commit = _git(root, 'rev-parse', '--verify', 'HEAD^{commit}').decode('ascii').strip()
    if workflow_commit != identity['workflow_commit']:
        raise EvidenceError('unexpected_workflow_checkout')
    origin = _git(root, 'remote', 'get-url', 'origin').decode('ascii').strip()
    if origin not in (ORIGIN, ORIGIN + '.git'):
        raise EvidenceError('unexpected_origin')
    # Fetch only the exact SHA from the fixed public repository. Do not checkout
    # the target, persist credentials, change refs, or execute fetched code.
    _git(root, '-c', 'protocol.file.allow=never', 'fetch', '--no-tags', '--no-recurse-submodules', '--depth=1', 'origin', request['commit'], timeout=90)
    fetched = _git(root, 'rev-parse', '--verify', 'FETCH_HEAD^{commit}').decode('ascii').strip()
    if fetched != request['commit']:
        raise EvidenceError('unexpected_fetched_commit')
    write_receipt(root / 'artifacts' / 'receipt.json', collect(root, request, **identity))
    print('Source evidence receipt saved (content not logged).')


def main():
    try:
        if sys.argv[1:] == ['matrix']:
            _identity()
            matrix = prepare_matrix(os.environ.get('SOURCE_REQUESTS_JSON', ''))
            with open(os.environ['GITHUB_OUTPUT'], 'a', encoding='utf-8') as out:
                out.write('matrix=' + json.dumps(matrix, separators=(',', ':')) + '\n')
        elif sys.argv[1:] == ['collect']:
            _collect_from_actions()
        else:
            raise EvidenceError('unsupported_command')
    except (EvidenceError, KeyError, OSError, UnicodeError) as e:
        print('Source evidence refused: ' + (str(e) if isinstance(e, EvidenceError) else 'runtime_error'), file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
