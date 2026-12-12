"""Anonymous product analytics with PostHog (off unless POSTHOG_API_KEY is set).

Events carry only ids, enums and counts: never a title, a message, an
argument, a name or a label. The distinct id is the frontend's per-session
X-Analytics-Id (32 hex characters), otherwise "anonymous"; never the profile.
A failure is logged and swallowed, and the SDK sends from a background queue,
so analytics never slows or breaks a request.
"""

import logging
import os
import re
from typing import Annotated, Any, Protocol

from fastapi import Depends, Header, Request

logger = logging.getLogger("agora.analytics")

DEFAULT_HOST = "https://eu.i.posthog.com"
ANONYMOUS = "anonymous"
_ID = re.compile(r"[0-9a-f]{32}")


class Client(Protocol):  # posthog.Posthog, or a fake in tests
    def capture(self, event: str, **kwargs: Any) -> Any: ...

    def shutdown(self) -> None: ...


class Analytics:
    def __init__(self, client: Client | None = None) -> None:
        self.client = client

    @classmethod
    def from_env(cls) -> "Analytics":
        key = os.getenv("POSTHOG_API_KEY", "").strip()
        if not key:
            return cls(None)  # off: no client, no network
        from posthog import Posthog

        host = os.getenv("POSTHOG_HOST", "").strip() or DEFAULT_HOST
        return cls(Posthog(key, host=host, disable_geoip=True))

    @property
    def enabled(self) -> bool:
        return self.client is not None

    def capture(self, distinct_id: str, event: str, **properties: Any) -> None:
        if self.client is None:
            return
        try:
            self.client.capture(event, distinct_id=distinct_id, properties=properties)
        except Exception:  # noqa: BLE001 - analytics must never break a request
            logger.warning("analytics: could not queue %s", event)

    def shutdown(self) -> None:
        """Send what is still queued (on app shutdown)."""
        if self.client is None:
            return
        try:
            self.client.shutdown()
        except Exception:  # noqa: BLE001
            logger.warning("analytics: shutdown failed")


def distinct_id(header: str | None) -> str:
    value = (header or "").strip().lower()
    return value if _ID.fullmatch(value) else ANONYMOUS


class Tracker:
    """Analytics for one request, with its distinct id."""

    def __init__(self, analytics: Analytics, distinct: str) -> None:
        self.analytics = analytics
        self.distinct_id = distinct

    def __call__(self, event: str, **properties: Any) -> None:
        self.analytics.capture(self.distinct_id, event, **properties)


def get_tracker(
    request: Request,
    x_analytics_id: Annotated[str | None, Header()] = None,
) -> Tracker:
    analytics = getattr(request.app.state, "analytics", None) or Analytics(None)
    return Tracker(analytics, distinct_id(x_analytics_id))


TrackerDep = Annotated[Tracker, Depends(get_tracker)]
