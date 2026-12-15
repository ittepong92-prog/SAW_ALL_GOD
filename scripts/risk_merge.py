"""Fail-closed, owner-enabled merge of three inert documentation files only."""
import json
import os
import re
import urllib.request

ALLOWLIST = frozenset({'docs/low-risk/notes.md', 'docs/low-risk/examples.md',
                       'docs/low-risk/changelog.md'})
CI_PATH = '.github/workflows/god-ci.yml'
CI_CONTEXT = 'god-ci'


def eligible(pr, files, tree, repo, head, base):
    try:
        if not all(re.fullmatch(r'[0-9a-f]{40}', x) for x in (head, base)):
            return False
        if (pr['state'] != 'open' or pr['draft'] is not False
                or pr['head']['sha'] != head or pr['base']['sha'] != base
                or pr['base']['ref'] != 'main'
                or pr['head']['repo']['full_name'] != repo
                or pr['base']['repo']['full_name'] != repo
                or not 1 <= len(files) == pr['changed_files'] <= len(ALLOWLIST)
                or tree['truncated'] is not False):
            return False
        modes = {x['path']: (x['mode'], x['type']) for x in tree['tree']}
        names = [f['filename'] for f in files]
        return (len(set(names)) == len(names) and all(
            f['filename'] in ALLOWLIST and f['status'] in ('added', 'modified')
            and 'previous_filename' not in f and type(f['changes']) is int
            and 0 <= f['changes'] <= 500
            and modes.get(f['filename']) == ('100644', 'blob') for f in files))
    except (KeyError, TypeError, ValueError):
        return False


def protected_rules(rules):
    try:
        types = {r['type'] for r in rules}
        return {'non_fast_forward', 'deletion'} <= types and any(
            r['type'] == 'pull_request'
            and r['parameters']['require_code_owner_review'] is True
            and r['parameters']['dismiss_stale_reviews_on_push'] is True
            for r in rules) and any(
            r['type'] == 'required_status_checks'
            and r['parameters']['strict_required_status_checks_policy'] is True
            and any(c['context'] == CI_CONTEXT and c['integration_id'] == 15368
                    for c in r['parameters']['required_status_checks']) for r in rules)
    except (KeyError, TypeError, ValueError):
        return False


def api(path, payload=None):
    repo = os.environ['GITHUB_REPOSITORY']
    if repo != 'ittepong92-prog/SAW_ALL_GOD':
        raise RuntimeError('Unexpected repository')
    req = urllib.request.Request('https://api.github.com/repos/' + repo + path,
        data=None if payload is None else json.dumps(payload).encode(),
        headers={'Authorization': 'Bearer ' + os.environ['GH_TOKEN'],
                 'Accept': 'application/vnd.github+json',
                 'Content-Type': 'application/json', 'X-GitHub-Api-Version': '2022-11-28'},
        method='GET' if payload is None else 'PUT')
    with urllib.request.urlopen(req, timeout=20) as response:
        return json.load(response)


def main():
    if os.environ.get('GOD_LOW_RISK_AUTOMERGE') != 'enabled':
        return 'disabled'
    with open(os.environ['GITHUB_EVENT_PATH'], encoding='utf-8') as f:
        run = json.load(f)['workflow_run']
    repo = os.environ['GITHUB_REPOSITORY']
    base = os.environ['GITHUB_SHA']
    head = run['head_sha']
    if (run['event'] != 'pull_request' or run['status'] != 'completed'
            or run['conclusion'] != 'success' or run['head_repository']['full_name'] != repo
            or run['path'].split('@', 1)[0] != CI_PATH or len(run['pull_requests']) != 1
            or not all(re.fullmatch(r'[0-9a-f]{40}', x) for x in (head, base))):
        return 'blocked: unverified CI event'
    workflow = api('/actions/workflows/god-ci.yml')
    if workflow['id'] != run['workflow_id'] or workflow['path'] != CI_PATH:
        return 'blocked: wrong workflow'
    number = run['pull_requests'][0]['number']
    if type(number) is not int or number < 1:
        return 'blocked: invalid PR'
    prefix = '/pulls/' + str(number)
    pr = api(prefix)
    if not 1 <= pr['changed_files'] <= len(ALLOWLIST):
        return 'blocked: file count'
    if api('/git/ref/heads/main')['object']['sha'] != base:
        return 'blocked: base advanced'
    if not protected_rules(api('/rules/branches/main')):
        return 'blocked: required rules absent'
    if not eligible(pr, api(prefix + '/files?per_page=100'),
                    api('/git/trees/' + head + '?recursive=1'), repo, head, base):
        return 'blocked: owner review required'
    # Native rules are still enforced. Exact head SHA prevents a changed PR from merging.
    result = api(prefix + '/merge', {'sha': head, 'merge_method': 'squash'})
    if result.get('merged') is not True:
        raise RuntimeError('GitHub did not merge the pull request')
    return 'merged: approved low-risk scope'


if __name__ == '__main__':
    try:
        print(main())
    except Exception:
        raise SystemExit('Blocked: policy or GitHub API failure; no retry')
