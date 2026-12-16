"""Provider-independent, fail-closed policy for device capability proposals.

This module is not an authentication authority or a remote execution service.
Only a trusted host may construct snapshots, grants and confirmation evidence.
A live adapter must revalidate them at execution time, enforce revocation and
bind authorization to the exact operation and target.
"""
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum

class Capability(Enum):
    HEALTH = "health"
    GUI_DIAGNOSTIC = "gui_diagnostic"

class Decision(Enum):
    ALLOW = "allow_proposal"
    DENY = "deny"

@dataclass(frozen=True)
class DeviceSnapshot:
    device_id: str
    online: bool
    observed_at: datetime
    capabilities: frozenset[Capability]

@dataclass(frozen=True)
class DeviceGrant:
    owner_id: str
    device_id: str
    capabilities: frozenset[Capability]
    expires_at: datetime
    revoked: bool = False

def _aware(value):
    return isinstance(value, datetime) and value.tzinfo is not None and value.utcoffset() is not None

def evaluate(owner_id: str, operation: Capability, device: DeviceSnapshot | None,
             grant: DeviceGrant | None, now: datetime, *, confirmed: bool = False) -> Decision:
    """Evaluate a bounded proposal; never perform an action or grant permission."""
    if not isinstance(operation, Capability) or not isinstance(device, DeviceSnapshot) or not isinstance(grant, DeviceGrant):
        return Decision.DENY
    if (not isinstance(owner_id, str) or not owner_id.strip() or owner_id != grant.owner_id
            or not isinstance(device.device_id, str) or not device.device_id.strip()
            or device.device_id != grant.device_id
            or device.online is not True or grant.revoked is not False):
        return Decision.DENY
    if not all(_aware(v) for v in (now, device.observed_at, grant.expires_at)):
        return Decision.DENY
    age = now - device.observed_at
    if not timedelta(0) <= age <= timedelta(seconds=60) or grant.expires_at <= now:
        return Decision.DENY
    if (not isinstance(device.capabilities, frozenset) or not isinstance(grant.capabilities, frozenset)
            or operation not in device.capabilities or operation not in grant.capabilities):
        return Decision.DENY
    if operation is Capability.GUI_DIAGNOSTIC and confirmed is not True:
        return Decision.DENY
    return Decision.ALLOW
