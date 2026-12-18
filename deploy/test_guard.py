"""Local admission-control tests with a simulated monotonic clock."""

import unittest

from guard import Guard
from workspaces import overlay, valid_name


class SecurityTests(unittest.TestCase):
    def test_unauthenticated_and_repeated_wrong_credentials(self):
        guard = Guard()
        for _ in range(16):
            self.assertEqual(guard.check("", False, False, 0).status_code, 204)
        for _ in range(12):
            self.assertEqual(guard.check("invalid", False, False, 0).status_code, 204)
        denied = guard.check("invalid", False, False, 1)
        self.assertEqual(denied.status_code, 429)
        self.assertEqual(denied.headers["Retry-After"], "59")
        self.assertEqual(guard.check("new", False, False, 60).status_code, 204)

    def test_approved_credential_still_has_a_connection_budget(self):
        guard = Guard()
        guard.check("known", False, True, 0)
        for _ in range(40):
            self.assertEqual(guard.check("known", True, False, 1).status_code, 204)
        self.assertEqual(guard.check("known", True, False, 1).status_code, 429)
        self.assertEqual(guard.check("known", False, False, 1).status_code, 204)
        self.assertEqual(guard.check("known", True, False, 61).status_code, 204)
        self.assertNotIn("known", str(guard.known))

    def test_admission_and_cache_bounds(self):
        guard = Guard()
        for i in range(100):
            guard.check(str(i), False, True, 0)
        self.assertEqual(len(guard.known), 64)
        self.assertEqual(guard.check("x" * 513, False, False, 1).status_code, 400)
        for _ in range(240):
            self.assertEqual(guard.check("", False, False, 1).status_code, 204)
        self.assertEqual(guard.check("", False, False, 2).status_code, 429)
        self.assertEqual(guard.check("", False, False, 11).status_code, 204)

    def test_workspace_names_and_mounts(self):
        for name in ["grader", "../path", "x.y", "a\n", "x" * 21, "a b", "a-b", ""]:
            self.assertFalse(valid_name(name))
            with self.assertRaises(ValueError):
                overlay([name])
        self.assertIn("source: private-guest", overlay(["guest"]))
        self.assertNotIn("source:", overlay(["guest"], testing=True))
        self.assertNotIn("ports:", overlay(["guest"]))
