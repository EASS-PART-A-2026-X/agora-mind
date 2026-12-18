"""Synthetic identities and a local signing key. No Google account or network."""

import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import factors
import httpx
import jwt
import pyotp
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import FastAPI, Request


class AccessTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        for cache in (
            factors.attempts,
            factors.sessions,
            factors.last_step,
            factors.pending,
        ):
            cache.clear()
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.directory = Path(temp.name)
        self.enterContext(patch.object(factors, "STORE", self.directory))
        self.enterContext(patch.object(factors, "started_step", 0))
        self.seed = pyotp.random_base32()
        (self.directory / "grader.totp").write_text(self.seed)
        self.config = {
            "host": "demo.test",
            "client_id": "test-id",
            "client_secret": "test",
            "subjects": {"grader": "user-1"},
        }
        app = FastAPI()
        app.include_router(factors.router)
        self.client = httpx.AsyncClient(
            base_url="https://demo.test",
            transport=httpx.ASGITransport(app=app),
            headers={
                "X-Agora-Principal": "grader",
                "X-Agora-Host": "demo.test",
                "Origin": "https://demo.test",
            },
        )
        self.addAsyncCleanup(self.client.aclose)

    async def login(self):
        return await self.client.post(
            "/_access/verify", data={"code": pyotp.TOTP(self.seed).now()}
        )

    def authorize(self, cookie, name="grader", host="demo.test"):
        return factors.allowed(
            Request(
                {
                    "type": "http",
                    "headers": [
                        (b"x-agora-principal", name.encode()),
                        (b"x-agora-host", host.encode()),
                        (b"cookie", f"{factors.COOKIE}={cookie}".encode()),
                    ],
                }
            )
        )

    async def test_otp_and_session_expiry(self):
        reply = await self.login()
        self.assertEqual(reply.status_code, 303)
        token = reply.cookies[factors.COOKIE]
        self.assertTrue(self.authorize(token))
        self.assertFalse(self.authorize(token, name="visitor"))
        self.assertFalse(self.authorize(token, host="other.test"))
        with patch.object(
            factors.time, "monotonic", return_value=time.monotonic() + 1801
        ):
            self.assertFalse(self.authorize(token))

    async def test_denials_and_rate(self):
        self.client.headers["Origin"] = "https://unrelated.test"
        self.assertEqual((await self.login()).status_code, 403)
        self.client.headers["Origin"] = "https://demo.test"
        for status in [403] * 5 + [429]:
            reply = await self.client.post(
                "/_access/verify", data={"code": "not-a-code"}
            )
            self.assertEqual(reply.status_code, status)
            self.assertNotIn(factors.COOKIE, reply.cookies)

    async def test_google_binding_and_state(self):
        (self.directory / "google.json").write_text(json.dumps(self.config))
        response = await self.login()
        self.assertNotIn(factors.COOKIE, response.cookies)
        self.assertEqual(response.status_code, 303)
        url = urlsplit(response.headers["location"])
        self.assertEqual(url.hostname, "accounts.google.com")
        params = parse_qs(url.query)
        self.assertEqual(params["code_challenge_method"], ["S256"])
        state = params["state"][0]

        async def callback(value):
            return await self.client.get(
                "/_access/callback", params={"state": value, "code": "test"}
            )

        with patch.object(
            factors,
            "google_claims",
            return_value={"nonce": params["nonce"][0], "sub": "user-1"},
        ) as exchange:
            self.assertEqual((await callback("other")).status_code, 403)
            exchange.assert_not_called()
            response = await callback(state)
            self.assertEqual(response.status_code, 303)
            self.assertTrue(self.authorize(response.cookies[factors.COOKIE]))
            self.assertEqual((await callback(state)).status_code, 403)
            exchange.assert_awaited_once()

    async def test_google_wrong_identity_denied(self):
        (self.directory / "google.json").write_text(json.dumps(self.config))
        response = await self.login()
        params = parse_qs(urlsplit(response.headers["location"]).query)
        with patch.object(
            factors,
            "google_claims",
            return_value={"nonce": params["nonce"][0], "sub": "wrong-person"},
        ):
            result = await self.client.get(
                "/_access/callback",
                params={"state": params["state"][0], "code": "test"},
            )
            self.assertEqual(result.status_code, 403)
            self.assertNotIn(factors.COOKIE, result.cookies)

    async def test_signed_tokens_checked_without_network(self):
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(key.public_key()))
        jwk.update(kid="test-key", alg="RS256", use="sig")
        claims = {
            "iss": "https://accounts.google.com",
            "sub": "user-1",
            "nonce": "n",
            "aud": "test-id",
            "exp": int(time.time()) + 120,
            "iat": int(time.time()),
        }

        def mock(request):
            if request.url.path == "/token":
                return httpx.Response(
                    200,
                    json={
                        "id_token": jwt.encode(
                            claims, key, algorithm="RS256", headers={"kid": "test-key"}
                        )
                    },
                )
            return httpx.Response(200, json={"keys": [jwk]})

        async with httpx.AsyncClient(transport=httpx.MockTransport(mock)) as client:
            valid = await factors.google_claims(client, self.config, "code", "verifier")
            self.assertEqual(valid["sub"], "user-1")
            claims["aud"] = "someone-else"
            with self.assertRaises(jwt.InvalidAudienceError):
                await factors.google_claims(client, self.config, "code", "verifier")
