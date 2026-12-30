"""Synthetic provider announcements only; no SSH, Docker or application data."""

import contextlib
import importlib.machinery
import importlib.util
import io
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

loader = importlib.machinery.SourceFileLoader(
    "demo_tunnel", str(Path(__file__).with_name("demo"))
)
spec = importlib.util.spec_from_loader(loader.name, loader)
demo = importlib.util.module_from_spec(spec)
loader.exec_module(demo)


class TunnelTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        for name, file in (
            ("SOCKET", "socket"),
            ("ADDRESS", "url"),
            ("TUNNEL_LOG", "log"),
        ):
            self.enterContext(patch.object(demo, name, root / file))
        self.run = self.enterContext(patch.object(demo.subprocess, "run"))
        self.compose = self.enterContext(patch.object(demo, "compose"))
        self.verify = self.enterContext(patch.object(demo, "check_public"))

    def test_url_uses_latest_announced_domain_and_verifies_before_saving(self):
        demo.SOCKET.touch()
        demo.ADDRESS.write_text("https://old.app.lhr.life")
        demo.TUNNEL_LOG.write_bytes(
            b'{"subject":"old.app.lhr.life"}\n{"subject":"new.app.lhr.life"}\n'
        )
        with contextlib.redirect_stdout(io.StringIO()) as output:
            demo.tunnel_url()
        self.verify.assert_called_once_with("https://new.app.lhr.life")
        self.assertEqual(output.getvalue().strip(), "https://new.app.lhr.life")
        self.assertEqual(demo.ADDRESS.read_text(), "https://new.app.lhr.life")

    def test_unverified_domain_does_not_replace_saved_address(self):
        demo.SOCKET.touch()
        demo.ADDRESS.write_text("https://old.app.lhr.life")
        demo.TUNNEL_LOG.write_bytes(b'{"subject":"new.app.lhr.life"}')
        self.verify.side_effect = SystemExit("unavailable")
        with self.assertRaises(SystemExit):
            demo.tunnel_url()
        self.assertEqual(demo.ADDRESS.read_text(), "https://old.app.lhr.life")

    def test_hide_cleans_stale_socket_even_if_master_has_exited(self):
        for file in (demo.SOCKET, demo.ADDRESS, demo.TUNNEL_LOG):
            file.touch()
        self.run.return_value = subprocess.CompletedProcess([], 255)
        demo.hide()
        self.assertFalse(
            any(file.exists() for file in (demo.SOCKET, demo.ADDRESS, demo.TUNNEL_LOG))
        )

    def test_fallback_keeps_provider_log_after_startup(self):
        def announce(*args, **kwargs):
            demo.SOCKET.touch()
            kwargs["stdout"].write(b'{"subject":"initial.app.lhr.life"}\n')
            kwargs["stdout"].flush()
            return subprocess.CompletedProcess([], 0)

        self.run.side_effect = announce
        with patch.object(demo, "tunnel_url") as show:
            demo.fallback()
        show.assert_called_once()
        self.assertEqual(demo.ADDRESS.read_text(), "https://initial.app.lhr.life")
        self.assertIn(b"initial.app.lhr.life", demo.TUNNEL_LOG.read_bytes())
        self.assertEqual(demo.TUNNEL_LOG.stat().st_mode & 0o777, 0o600)


if __name__ == "__main__":
    unittest.main()
