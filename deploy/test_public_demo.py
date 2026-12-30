"""Public URL probes use synthetic HTML/JSON only, never a real tunnel."""

import importlib.machinery
import importlib.util
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

loader = importlib.machinery.SourceFileLoader(
    "public_demo", str(Path(__file__).with_name("demo"))
)
spec = importlib.util.spec_from_loader(loader.name, loader)
demo = importlib.util.module_from_spec(spec)
loader.exec_module(demo)


def response(body, status=200):
    result = MagicMock(status=status)
    result.read.return_value = body
    result.getheader.return_value = ""
    return result


class PublicProbeTests(unittest.TestCase):
    def setUp(self):
        self.connection = MagicMock()
        self.enterContext(
            patch.object(
                demo.http.client, "HTTPSConnection", return_value=self.connection
            )
        )
        self.enterContext(patch.object(demo.time, "sleep"))
        self.hide = self.enterContext(patch.object(demo, "hide"))

    def test_public_requires_both_react_and_api_without_a_login_challenge(self):
        self.connection.getresponse.side_effect = [
            response(b'<script type="module" src="/assets/app.js"></script>'),
            response(b'{"status":"ok"}'),
        ]
        with patch.object(demo, "public_mode", return_value=True):
            demo.check_public("https://synthetic.app.lhr.life")
        self.assertEqual(self.connection.request.call_count, 2)
        self.connection.request.assert_called_with("GET", "/api/health")
        self.hide.assert_not_called()

    def test_expired_provider_page_is_not_a_working_public_app(self):
        self.connection.getresponse.return_value = response(
            b"This tunnel isn't connected"
        )
        with (
            patch.object(demo, "public_mode", return_value=True),
            self.assertRaises(SystemExit),
        ):
            demo.check_public("https://synthetic.app.lhr.life")
        self.hide.assert_called_once()

    def test_protected_mode_still_rejects_a_page_without_login(self):
        self.connection.getresponse.return_value = response(
            b'<script type="module" src="/assets/app.js"></script>'
        )
        with (
            patch.object(demo, "public_mode", return_value=False),
            self.assertRaises(SystemExit),
        ):
            demo.check_public("https://synthetic.app.lhr.life")
        self.hide.assert_called_once()


if __name__ == "__main__":
    unittest.main()
