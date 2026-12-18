"""Single-worker admission control for the small classroom deployment.

Only Caddy can reach this service. The tunnel address is shared, so use a
bounded global budget, never a visitor-supplied IP. Caddy still authenticates
every request. A recent success only exempts the same credential from the
budget for new logins. All state disappears on restart.
"""

import hashlib
import logging
import math
import secrets
import time
from collections import deque

from fastapi import FastAPI, Request, Response

log = logging.getLogger("uvicorn.error")
app = FastAPI(openapi_url=None, docs_url=None, redoc_url=None)


class Budget:
    def __init__(self, limit: int, window: int):
        self.limit, self.window = limit, window
        self.times = deque()

    def admit(self, now: float) -> int:
        while self.times and self.times[0] + self.window <= now:
            self.times.popleft()
        if len(self.times) >= self.limit:
            return max(1, math.ceil(self.times[0] + self.window - now))
        self.times.append(now)
        return 0


class Guard:
    def __init__(self):
        self.secret = secrets.token_bytes(32)
        # A single fresh Streamlit page can require over 100 local files.
        self.assets = Budget(1500, 10)
        self.requests = Budget(240, 10)
        self.connections = Budget(40, 60)
        self.logins = Budget(12, 60)
        self.known = {}
        self.next_log = {}

    def deny(self, reason: str, wait: int, now: float):
        # Aggregate warnings to avoid flooding the log. No headers or URLs.
        if now >= self.next_log.get(reason, 0):
            log.warning("security event=throttled budget=%s retry_s=%d", reason, wait)
            self.next_log[reason] = now + 10
        return Response(status_code=429, headers={"Retry-After": str(wait)})

    def check(
        self,
        authorization: str,
        connection: bool,
        accepted: bool,
        now: float,
        asset: bool = False,
    ):
        if len(authorization) > 512:
            return Response(status_code=400)
        key = hashlib.blake2s(authorization.encode(), key=self.secret).digest()
        if accepted:
            # Only the second, post-basic_auth internal RPC reaches this path.
            if not authorization:
                return Response(status_code=403)
            if len(self.known) >= 64 and key not in self.known:
                self.known.pop(next(iter(self.known)))
            self.known[key] = now + 3600
            return Response(status_code=204)
        budget = self.assets if asset and not connection else self.requests
        if wait := budget.admit(now):
            label = "assets" if budget is self.assets else "requests"
            return self.deny(label, wait, now)
        if (
            authorization
            and self.known.get(key, 0) <= now
            and (wait := self.logins.admit(now))
        ):
            return self.deny("login", wait, now)
        if connection and authorization and (wait := self.connections.admit(now)):
            return self.deny("connections", wait, now)
        return Response(status_code=204)


guard = Guard()


@app.get("/health")
async def health():
    return Response(status_code=204)


@app.get("/check")
@app.get("/accepted")
async def check(request: Request):
    # One event loop, no await between budget checks and updates.
    return guard.check(
        request.headers.get("authorization", ""),
        request.headers.get("x-agora-connect") == "yes",
        request.url.path == "/accepted",
        time.monotonic(),
        asset=request.headers.get("x-agora-asset") == "yes",
    )
