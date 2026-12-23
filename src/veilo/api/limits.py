"""Protect the service: a limit on request size and on requests per client."""

import time
from collections.abc import Callable

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

MAX_BODY_BYTES = 1024 * 1024
WINDOW_SECONDS = 60.0


class BodyLimit:
    """Refuse bodies over the limit.

    The Content-Length header can be missing or wrong, so the bytes are counted as they arrive.
    """

    def __init__(self, app: ASGIApp, max_bytes: int = MAX_BODY_BYTES) -> None:
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        body = bytearray()
        more = True
        while more:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            body += message.get("body", b"")
            more = message.get("more_body", False)
            if len(body) > self.max_bytes:
                response = JSONResponse({"detail": "The body is over 1 MB."}, status_code=413)
                await response(scope, receive, send)
                return
        sent = False

        async def replay() -> Message:
            nonlocal sent
            if sent:
                return await receive()
            sent = True
            return {"type": "http.request", "body": bytes(body), "more_body": False}

        await self.app(scope, replay, send)


class RateLimit:
    """Allow a number of requests per client address per minute.

    Counts live in this process only, so several servers would each have their own limit.
    """

    def __init__(
        self, app: ASGIApp, per_minute: int, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self.app = app
        self.per_minute = per_minute
        self.clock = clock
        self._window = 0
        self._counts: dict[str, int] = {}

    def allow(self, client: str) -> bool:
        window = int(self.clock() // WINDOW_SECONDS)
        if window != self._window:  # a new minute: forget everyone, so memory cannot grow
            self._window, self._counts = window, {}
        self._counts[client] = self._counts.get(client, 0) + 1
        return self._counts[client] <= self.per_minute

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and scope["path"] != "/health":
            client = scope["client"][0] if scope.get("client") else "unknown"
            if not self.allow(client):
                response = JSONResponse(
                    {"detail": "Too many requests. Try again in a minute."},
                    status_code=429,
                    headers={"Retry-After": str(int(WINDOW_SECONDS))},
                )
                await response(scope, receive, send)
                return
        await self.app(scope, receive, send)
