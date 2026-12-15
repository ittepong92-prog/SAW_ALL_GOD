import unittest
from datetime import datetime, timedelta, timezone
from dataclasses import replace
from saw_all_god.device_control import (
    Capability, DeviceSnapshot, DeviceGrant, Decision, evaluate,
)

class DevicePolicyTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 15, tzinfo=timezone.utc)
        self.device = DeviceSnapshot("device-a", True, self.now, frozenset({Capability.HEALTH, Capability.GUI_DIAGNOSTIC}))
        self.grant = DeviceGrant("owner-a", "device-a", frozenset({Capability.HEALTH}), self.now + timedelta(minutes=2))
    def check(self, device=None, grant=None, operation=Capability.HEALTH, owner="owner-a", confirmed=False):
        return evaluate(owner, operation, self.device if device is None else device,
                        self.grant if grant is None else grant, self.now, confirmed=confirmed)
    def test_approved_health(self):
        self.assertEqual(self.check(), Decision.ALLOW)
    def test_wrong_owner(self):
        self.assertEqual(self.check(owner="other"), Decision.DENY)
    def test_wrong_device(self):
        self.assertEqual(self.check(device=replace(self.device, device_id="device-b")), Decision.DENY)
    def test_offline(self):
        self.assertEqual(self.check(device=replace(self.device, online=False)), Decision.DENY)
    def test_stale(self):
        self.assertEqual(self.check(device=replace(self.device, observed_at=self.now-timedelta(seconds=61))), Decision.DENY)
    def test_future_observation(self):
        self.assertEqual(self.check(device=replace(self.device, observed_at=self.now+timedelta(seconds=1))), Decision.DENY)
    def test_revoked(self):
        self.assertEqual(self.check(grant=replace(self.grant, revoked=True)), Decision.DENY)
    def test_expired(self):
        self.assertEqual(self.check(grant=replace(self.grant, expires_at=self.now)), Decision.DENY)
    def test_ungranted_operation(self):
        self.assertEqual(self.check(operation=Capability.GUI_DIAGNOSTIC), Decision.DENY)
    def test_unadvertised_operation(self):
        self.assertEqual(self.check(device=replace(self.device, capabilities=frozenset())), Decision.DENY)
    def test_unknown_operation(self):
        self.assertEqual(self.check(operation="shell"), Decision.DENY)
    def test_untyped_operation(self):
        self.assertEqual(self.check(operation="health"), Decision.DENY)
    def test_gui_requires_confirmation(self):
        grant=replace(self.grant, capabilities=frozenset({Capability.GUI_DIAGNOSTIC}))
        self.assertEqual(self.check(grant=grant, operation=Capability.GUI_DIAGNOSTIC), Decision.DENY)
        self.assertEqual(self.check(grant=grant, operation=Capability.GUI_DIAGNOSTIC, confirmed=True), Decision.ALLOW)
    def test_naive_timestamp(self):
        self.assertEqual(self.check(device=replace(self.device, observed_at=self.now.replace(tzinfo=None))), Decision.DENY)
    def test_non_boolean_confirmation(self):
        grant=replace(self.grant, capabilities=frozenset({Capability.GUI_DIAGNOSTIC}))
        self.assertEqual(self.check(grant=grant, operation=Capability.GUI_DIAGNOSTIC, confirmed="true"), Decision.DENY)
    def test_no_grant(self):
        self.assertEqual(evaluate("owner-a", Capability.HEALTH, self.device, None, self.now), Decision.DENY)
