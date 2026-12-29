"""Queue requests before sync auth dependencies can exhaust the database pool."""
import anyio
from starlette.responses import JSONResponse


class RequestCapacity:
    def __init__(self, app, capacity: int):
        self.app = app
        self.slots = anyio.CapacityLimiter(capacity)

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or not scope["path"].startswith("/api/"):
            return await self.app(scope, receive, send)

        # Keep worker threads free for routes that already have a DB session.
        # Apply the deadline to waiting only, never interrupt an in-flight write.
        with anyio.move_on_after(15) as waiting:
            await self.slots.acquire()
        if waiting.cancelled_caught:
            response = JSONResponse({"detail": "Server busy. Try again later."},
                                    status_code=503, headers={"Retry-After": "5"})
            return await response(scope, receive, send)
        try:
            await self.app(scope, receive, send)
        finally:
            self.slots.release()
