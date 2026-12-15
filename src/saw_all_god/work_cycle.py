"""Portable, owner-reviewed task checkpoints; no I/O or action authorization."""
import json
from dataclasses import asdict, dataclass

ROLES = frozenset({'coordinator', 'developer', 'reviewer', 'tester', 'security_observer'})


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _texts(values):
    return isinstance(values, tuple) and all(_text(value) for value in values)


@dataclass(frozen=True)
class TaskCheckpoint:
    task_id: str
    goal: str
    constraints: tuple[str, ...]
    required_checks: tuple[str, ...]
    role: str

    def __post_init__(self):
        if not _text(self.task_id) or not _text(self.goal):
            raise ValueError('Task ID and goal are required')
        if not _texts(self.constraints) or not _texts(self.required_checks):
            raise ValueError('Constraints and checks must be tuples of nonempty text')
        if not self.required_checks or len(set(self.required_checks)) != len(self.required_checks):
            raise ValueError('Unique acceptance checks are required')
        if not _text(self.role) or self.role not in ROLES:
            raise ValueError('Unknown proposed role')

    def to_json(self):
        return json.dumps({'version': 1, **asdict(self)}, ensure_ascii=False)

    @classmethod
    def from_json(cls, raw):
        data = json.loads(raw)
        fields = {'version', 'task_id', 'goal', 'constraints', 'required_checks', 'role'}
        if not isinstance(data, dict) or set(data) != fields or type(data['version']) is not int or data['version'] != 1:
            raise ValueError('Unsupported checkpoint schema')
        for field in ('constraints', 'required_checks'):
            if not isinstance(data[field], list):
                raise ValueError('Expected a list of text')
            data[field] = tuple(data[field])
        del data['version']
        return cls(**data)


@dataclass(frozen=True)
class Check:
    name: str
    outcome: str
    evidence: str
    proposal: str = ''

    def __post_init__(self):
        if not _text(self.name) or self.outcome not in ('pass', 'fail') or not _text(self.evidence):
            raise ValueError('Check name, outcome and evidence reference are required')
        if not isinstance(self.proposal, str):
            raise ValueError('Proposal must be text')


def review(task: TaskCheckpoint, checks: list[Check]) -> dict:
    """Summarize reported results only; does not authenticate evidence or grant approval."""
    seen = {}
    for check in checks:
        if check.name not in task.required_checks or check.name in seen:
            raise ValueError('Unexpected or duplicate check')
        seen[check.name] = check
    missing = [name for name in task.required_checks if name not in seen]
    failures = [check for check in seen.values() if check.outcome == 'fail']
    status = 'needs_revision' if failures else 'pending' if missing else 'ready_for_review'
    return {
        'task_id': task.task_id,
        'status': status,
        'missing': missing,
        'counts': {
            'required': len(task.required_checks),
            'reported': len(seen),
            'passed': len(seen) - len(failures),
            'failed': len(failures),
            'missing': len(missing),
        },
        'checks': [
            {'name': name, 'outcome': seen[name].outcome, 'evidence': seen[name].evidence}
            if name in seen else {'name': name, 'outcome': 'missing', 'evidence': None}
            for name in task.required_checks
        ],
        'evidence_status': 'unverified',
        'lesson_candidates': [
            {'check': check.name, 'evidence': check.evidence, 'proposal': check.proposal}
            for check in failures
        ],
    }
