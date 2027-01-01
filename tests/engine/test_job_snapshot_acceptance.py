"""Tests for operator-approved live nesting snapshots."""
from __future__ import annotations

import unittest

from lasercalc_engine.rpc.jobs import JobHandle, JobRegistry


class JobSnapshotAcceptanceTests(unittest.TestCase):
    def test_any_displayed_complete_snapshot_can_be_accepted_once(self):
        handle = JobHandle("job-1")
        handle.publish_snapshot(1, "largest_area", False)
        self.assertEqual(handle.accept_snapshot(1), (False, None))

        handle.publish_snapshot(2, "perimeter", True)
        handle.publish_snapshot(3, "compactness", True)
        self.assertEqual(handle.accept_snapshot(1), (False, None))
        # The operator may still be looking at sequence 2 when sequence 3 arrives.
        self.assertEqual(handle.accept_snapshot(2), (True, "perimeter"))
        self.assertEqual(handle.accept_snapshot(3), (False, "perimeter"))
        self.assertEqual(handle.accepted_strategy(), "perimeter")
        self.assertEqual(handle.finalize_acceptance(), "perimeter")
        self.assertEqual(handle.accept_snapshot(2), (False, "perimeter"))

    def test_registry_routes_approval_to_active_job(self):
        registry = JobRegistry()
        handle = registry.register("job-2")
        handle.publish_snapshot(7, "compactness", True)
        self.assertEqual(registry.accept_snapshot("job-2", 7), (True, "compactness"))
        self.assertEqual(registry.accept_snapshot("missing", 7), (False, None))


if __name__ == "__main__":
    unittest.main()
