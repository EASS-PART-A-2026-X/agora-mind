"""Tailscale Funnel lifecycle with a fake CLI; no network, Docker or account."""

import contextlib
import importlib.machinery
import importlib.util
import io
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import vercel

loader = importlib.machinery.SourceFileLoader(
    "demo_funnel", str(Path(__file__).with_name("demo"))
)
spec = importlib.util.spec_from_loader(loader.name, loader)
demo = importlib.util.module_from_spec(spec)
loader.exec_module(demo)

HOST = "synthetic-mac.tail0000.ts.net"
URL = f"https://{HOST}"


class FunnelTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        for name in ("SOCKET", "ADDRESS", "TUNNEL_LOG", "CONFIG"):
            self.enterContext(patch.object(demo, name, root / name))
        demo.CONFIG.write_text(f"DEMO_PUBLIC=1\nDEMO_HOST={HOST}\n")
        self.state = "Running"
        self.run = self.enterContext(
            patch.object(demo.subprocess, "run", side_effect=self.cli)
        )
        self.enterContext(patch.object(demo, "compose"))
        self.enterContext(patch.object(demo, "check"))
        self.enterContext(patch.object(demo.os, "chdir"))
        self.verify = self.enterContext(patch.object(demo, "check_public"))
        self.enterContext(contextlib.redirect_stdout(io.StringIO()))

    def cli(self, command, **kwargs):
        value = {"BackendState": self.state, "Self": {"DNSName": HOST + "."}}
        return subprocess.CompletedProcess(command, 0, json.dumps(value))

    def commands(self):
        return [call.args[0][1:] for call in self.run.call_args_list]

    def test_start_exposes_only_the_public_gateway(self):
        demo.funnel()
        self.assertEqual(self.commands()[-1], ["funnel", "--bg", "8787"])
        self.assertEqual(demo.ADDRESS.read_text(), URL)
        self.verify.assert_called_once_with(URL, keep=True)

    def test_refuses_the_protected_demo_an_unlisted_host_and_signed_out(self):
        for config, state in (
            (f"DEMO_HOST={HOST}\n", "Running"),
            ("DEMO_PUBLIC=1\n", "Running"),
            (f"DEMO_PUBLIC=1\nDEMO_HOST={HOST}\n", "NeedsLogin"),
        ):
            demo.CONFIG.write_text(config)
            self.state = state
            with self.assertRaises(SystemExit):
                demo.funnel()
        self.assertFalse(any("funnel" in command for command in self.commands()))

    def test_watcher_repair_keeps_the_funnel(self):
        demo.ADDRESS.write_text(URL)
        with (
            patch.object(demo.sys, "argv", ["demo", "fallback"]),
            patch.dict(os.environ, {"AGORA_BRIDGE_REPAIR": "1"}),
            patch.object(demo, "fallback") as ssh,
        ):
            demo.main()
        ssh.assert_not_called()
        self.assertEqual(self.commands()[-1], ["funnel", "--bg", "8787"])

    def test_hide_closes_the_public_address(self):
        demo.ADDRESS.write_text(URL)
        demo.hide()
        self.assertEqual(self.commands(), [["funnel", "--https=443", "off"]])
        self.assertFalse(demo.ADDRESS.exists())

    def test_vercel_accepts_the_fixed_address(self):
        with patch.object(vercel.subprocess, "run") as run:
            run.return_value = subprocess.CompletedProcess([], 0, URL + "\n")
            self.assertEqual(vercel.current_tunnel(), URL)


class ProbeTests(unittest.TestCase):
    def test_a_network_fault_does_not_close_a_fixed_address(self):
        with (
            patch.object(demo.http.client, "HTTPSConnection") as connection,
            patch.object(demo.time, "sleep"),
            patch.object(demo, "hide") as hide,
        ):
            connection.return_value.request.side_effect = OSError("offline")
            with self.assertRaises(SystemExit):
                demo.check_public(URL, keep=True)
            hide.assert_not_called()
            with self.assertRaises(SystemExit):
                demo.check_public("https://synthetic.app.lhr.life")
            hide.assert_called_once()


if __name__ == "__main__":
    unittest.main()
