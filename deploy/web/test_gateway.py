"""Tests use a fake HTTP transport only; never touch a database or model."""

import importlib.util
import unittest
from pathlib import Path

import httpx
from fastapi.testclient import TestClient

spec = importlib.util.spec_from_file_location(
    "gateway", Path(__file__).with_name("gateway.py")
)
gateway = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gateway)


class GatewayTests(unittest.TestCase):
    def setUp(self):
        self.calls = []

        def upstream(request):
            self.calls.append(request)
            return httpx.Response(
                201 if request.method == "POST" else 200, json={"id": 2}
            )

        self.app = gateway.create_app(
            backend_url="http://backend:8000",
            origins=["https://web.example"],
            transport=httpx.MockTransport(upstream),
        )
        self.client = TestClient(self.app)
        self.client.__enter__()

    def tearDown(self):
        self.client.__exit__(None, None, None)

    def test_rejects_untrusted_and_absent_write_origins(self):
        for origin in [None, "https://evil.example", "null"]:
            headers = {"origin": origin} if origin else {}
            self.assertEqual(
                self.client.post(
                    "/api/scenarios", headers=headers, json={}
                ).status_code,
                403,
            )
        self.assertEqual(self.calls, [])

    def test_forwards_allowed_write_without_credentials(self):
        r = self.client.post(
            "/api/scenarios",
            json={"title": "Test"},
            headers={
                "origin": "https://web.example",
                "authorization": "secret",
                "cookie": "secret",
            },
        )
        self.assertEqual(r.status_code, 201)
        self.assertNotIn("authorization", self.calls[0].headers)
        self.assertNotIn("cookie", self.calls[0].headers)
        self.assertEqual(r.headers["cache-control"], "no-store")

    def test_denies_non_api_endpoints_and_arbitrary_proxy_targets(self):
        for path in [
            "docs",
            "openapi.json",
            "reply",
            "assess",
            "https://evil.example",
            "scenarios/1/hidden_limit",
        ]:
            self.assertEqual(self.client.get("/api/" + path).status_code, 404)
        self.assertEqual(self.calls, [])

    def test_limits_request_body(self):
        r = self.client.post(
            "/api/scenarios",
            content=b"x" * 400001,
            headers={"origin": "https://web.example"},
        )
        self.assertEqual(r.status_code, 413)
        self.assertEqual(self.calls, [])

    def test_preflight_has_exact_origin(self):
        r = self.client.options(
            "/api/scenarios",
            headers={
                "origin": "https://web.example",
                "access-control-request-method": "POST",
                "access-control-request-headers": "content-type",
            },
        )
        self.assertEqual(
            r.headers["access-control-allow-origin"], "https://web.example"
        )
        self.assertNotIn("access-control-allow-credentials", r.headers)

    def test_upstream_timeout_never_retries_a_write(self):
        def fail(request):
            self.calls.append(request)
            raise httpx.ReadTimeout("lost")

        self.client.__exit__(None, None, None)
        self.app = gateway.create_app(
            backend_url="http://backend:8000",
            origins=["https://web.example"],
            transport=httpx.MockTransport(fail),
        )
        self.client = TestClient(self.app)
        self.client.__enter__()
        r = self.client.post(
            "/api/attempts/1/rounds", json={}, headers={"origin": "https://web.example"}
        )
        self.assertEqual(r.status_code, 504)
        self.assertIn("may have been saved", r.json()["detail"])
        self.assertEqual(len(self.calls), 1)

    def test_requires_explicit_origins(self):
        with self.assertRaises(ValueError):
            gateway.create_app(origins=[])


if __name__ == "__main__":
    unittest.main()
