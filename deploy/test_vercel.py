"""Bridge process and route recovery checks; no real Vercel, SSH or database."""

import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import vercel


class WatcherTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        for name, file in (("CONFIG", "config"), ("PID", "pid")):
            self.enterContext(patch.object(vercel, name, self.root / file))

    def test_route_repair_checks_url_before_starting_a_replacement(self):
        with patch.object(vercel.subprocess, "run") as run:
            run.side_effect = [
                subprocess.CompletedProcess([], 1, ""),
                subprocess.CompletedProcess([], 0, "https://new.app.lhr.life\n"),
            ]
            self.assertEqual(vercel.current_tunnel(), "https://new.app.lhr.life")
        self.assertEqual(
            [call.args[0][-1] for call in run.call_args_list], ["url", "fallback"]
        )
        self.assertTrue(
            all(
                call.kwargs["env"]["AGORA_BRIDGE_REPAIR"] == "1"
                for call in run.call_args_list
            )
        )

    def test_an_unverified_hostname_is_not_registered(self):
        with patch.object(vercel.subprocess, "run") as run:
            run.return_value = subprocess.CompletedProcess(
                [], 0, "https://unrelated.example\n"
            )
            with self.assertRaises(RuntimeError):
                vercel.current_tunnel()

    def test_pid_file_does_not_authorize_stopping_an_unrelated_process(self):
        vercel.PID.write_text("123")
        with patch.object(
            vercel.subprocess,
            "run",
            return_value=subprocess.CompletedProcess([], 0, "unrelated-program"),
        ):
            self.assertFalse(vercel.running())

    def test_stop_removes_the_remote_route_even_when_the_watcher_is_gone(self):
        vercel.CONFIG.touch()
        with (
            patch.object(vercel, "running", return_value=False),
            patch.object(vercel, "request") as request,
        ):
            vercel.shutdown()
        request.assert_called_once_with("/api/_bridge", {"url": None})

    def test_private_settings_never_accept_public_read_permissions(self):
        vercel.CONFIG.write_text(json.dumps({"origin": vercel.ORIGIN, "key": "a" * 43}))
        vercel.CONFIG.chmod(0o644)
        with self.assertRaises(RuntimeError):
            vercel.settings()
        vercel.CONFIG.chmod(0o600)
        self.assertEqual(vercel.settings()["origin"], vercel.ORIGIN)


if __name__ == "__main__":
    unittest.main()
