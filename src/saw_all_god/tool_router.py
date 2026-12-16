"""Read-only tool selection and dispatch for a trusted host, not a model sandbox."""
from dataclasses import dataclass
from typing import Callable, Iterable, Mapping


READ_OPERATIONS = frozenset({'repo.read', 'memory.read', 'docs.search', 'status.read'})


class ToolDenied(RuntimeError):
    """No authorized and available adapter matches the request."""


def _literal(value: str) -> bool:
    return (isinstance(value, str) and bool(value) and value == value.strip()
            and not any(c in value for c in '*?[]')
            and not any(ord(c) < 32 or ord(c) == 127 for c in value))


@dataclass(frozen=True)
class Request:
    operation: str
    resource: str


@dataclass(frozen=True)
class Capability:
    tool_id: str
    operation: str
    resource: str
    verified: bool = False
    priority: int = 100

    def __post_init__(self):
        if not _literal(self.tool_id) or not _literal(self.resource):
            raise ValueError('Tool ID and resource must be non-wildcard literals')
        if self.operation not in READ_OPERATIONS:
            raise ValueError('Only supported read operations may be registered')
        if type(self.verified) is not bool or type(self.priority) is not int or self.priority < 0:
            raise ValueError('Invalid verification flag or priority')


class ToolRouter:
    """Construct only from owner-approved host configuration and trusted callables.

    Verification flags are host assertions, not proof of OAuth or adapter safety.
    Stop/revoke apply to future dispatches in this single-threaded process only.
    The host and provider must independently authorize every downstream request.
    """

    def __init__(self, capabilities: Iterable[Capability],
                 adapters: Mapping[str, Callable[[Request], object]]):
        self._capabilities = tuple(capabilities)
        self._adapters = dict(adapters)
        self._revoked = set()
        self._stopped = False

    def select(self, request: Request) -> Capability:
        if self._stopped or request.operation not in READ_OPERATIONS or not _literal(request.resource):
            raise ToolDenied('Operation unavailable or denied')
        candidates = [cap for cap in self._capabilities
                      if cap.verified and cap.tool_id not in self._revoked
                      and cap.operation == request.operation and cap.resource == request.resource
                      and callable(self._adapters.get(cap.tool_id))]
        if not candidates:
            raise ToolDenied('No verified adapter with matching scope')
        return min(candidates, key=lambda cap: (cap.priority, cap.tool_id))

    def execute(self, request: Request) -> object:
        capability = self.select(request)
        # Do not retry or fall back automatically after an adapter failure.
        return self._adapters[capability.tool_id](request)

    def revoke(self, tool_id: str) -> None:
        self._revoked.add(tool_id)

    def stop(self) -> None:
        self._stopped = True
