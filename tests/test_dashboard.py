import time
import unittest
from unittest.mock import patch

from veridistrict.ui import Dashboard


class DashboardTests(unittest.TestCase):
    def setUp(self):
        self.dashboard = Dashboard()
        self.addCleanup(self.dashboard.network.close)
        self.act("start")

    def act(self, name):
        return self.dashboard.action(name, "class-1")

    def test_premature_late_and_repeated_actions(self):
        original = self.dashboard.pending
        self.assertEqual(self.act("start")["code"], "FINISH_OR_STOP_PENDING_TASK")
        self.assertEqual(self.act("late")["code"], "STOP_REQUIRED")
        self.assertIs(self.dashboard.pending, original)
        self.assertEqual(self.dashboard.state()["network"]["tasks"][0]["state"], "RUNNING")
        self.assertEqual(self.act("continue")["last"]["status"], "COMPLETE")
        self.assertEqual(self.act("continue")["code"], "NO_PENDING_TASK")
        self.assertEqual(self.dashboard.state()["network"]["receipt_count"], 1)

    def test_stop_late_and_restart(self):
        self.assertEqual(self.act("stop")["last"]["code"], "TASK_CANCELLED")
        late = self.act("late")
        self.assertEqual(late["last"], {"ok": False, "code": "TASK_CANCELLED"})
        self.assertEqual(late["network"]["receipt_count"], 0)
        self.assertTrue(self.act("start")["pending"])

    def test_restart_directly_after_stop(self):
        self.act("stop")
        self.assertTrue(self.act("start")["pending"])
        self.assertEqual(self.act("late")["code"], "STOP_REQUIRED")
        self.assertEqual(self.act("continue")["last"]["status"], "COMPLETE")

    def test_expired_assignment_recovery(self):
        with patch("time.time", return_value=time.time() + 125):
            result = self.act("continue")
        self.assertEqual(result["last"]["status"], "GRANT_EXPIRED")
        self.assertEqual(result["network"]["receipt_count"], 0)
        self.assertEqual(result["network"]["tasks"][0]["state"], "CANCELLED")
        self.assertTrue(self.act("start")["pending"])

    def test_failed_discovery_does_not_leave_pending_task(self):
        self.act("stop")
        store = self.dashboard.network.gateway.store
        with store.db:
            store.execute("UPDATE agents SET active=0 WHERE owner_id='board'")
        self.assertEqual(self.act("start")["code"], "NO_ELIGIBLE_PARTNER")
        self.assertIsNone(self.dashboard.pending)
