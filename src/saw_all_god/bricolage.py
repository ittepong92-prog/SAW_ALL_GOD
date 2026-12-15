"""Bounded composition of owner-approved read operations and local comparisons."""
from dataclasses import dataclass

from .tool_router import READ_OPERATIONS, Request, ToolDenied, _literal


@dataclass(frozen=True)
class ReadStep:
    name: str
    request: Request
    fields: tuple[str, ...]


@dataclass(frozen=True)
class ChainResult:
    state: str
    receipts: dict
    failed_step: str | None = None
    matches: bool | None = None


def run_chain(steps, execute, *, compare=None):
    """Execute a trusted host's static plan through Gateway.execute.

    Adapter responses remain untrusted data. Only explicitly selected scalar
    fields enter the returned report; none can modify the plan or call tools.
    No automatic retry, installation, write, scheduling or permission change.
    The host must select non-sensitive report fields and enforce provider scope.
    """
    if not isinstance(steps, tuple) or not 1 <= len(steps) <= 8:
        raise ValueError('Expected a tuple of one to eight read steps')
    names = {}
    for step in steps:
        if (not isinstance(step, ReadStep) or not _literal(step.name)
                or step.name in names or not isinstance(step.request, Request)
                or step.request.operation not in READ_OPERATIONS
                or not _literal(step.request.resource)
                or not isinstance(step.fields, tuple) or not 1 <= len(step.fields) <= 8
                or not all(_literal(field) for field in step.fields)
                or len(set(step.fields)) != len(step.fields)):
            raise ValueError('Invalid read plan')
        names[step.name] = step.fields
    if compare is not None:
        if (not isinstance(compare, tuple) or len(compare) != 3
                or not all(_literal(value) for value in compare)
                or compare[0] == compare[1]
                or compare[2] not in names.get(compare[0], ())
                or compare[2] not in names.get(compare[1], ())):
            raise ValueError('Invalid comparison')
    receipts = {}
    for step in steps:
        try:
            raw = execute(step.request)
            if type(raw) is not dict:
                raise ValueError('Expected a plain mapping')
            selected = {}
            for field in step.fields:
                value = raw[field]
                if type(value) not in (str, int, bool) or (type(value) is str and len(value) > 512):
                    raise ValueError('Invalid scalar receipt')
                selected[field] = value
            receipts[step.name] = selected
        except ToolDenied:
            return ChainResult('blocked', receipts, step.name)
        except Exception:
            return ChainResult('failed', receipts, step.name)
    if compare is None:
        return ChainResult('passed', receipts)
    left, right, field = compare
    a, b = receipts[left][field], receipts[right][field]
    match = type(a) is type(b) and a == b
    return ChainResult('passed' if match else 'mismatch', receipts, matches=match)
