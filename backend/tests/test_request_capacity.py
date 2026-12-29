import asyncio

from app.core.request_capacity import RequestCapacity


def test_capacity_and_exception_release():
    async def scenario():
        active = peak = 0

        async def app(scope, receive, send):
            nonlocal active, peak
            if scope.get("fail"):
                raise ValueError("expected")
            active += 1
            peak = max(peak, active)
            await asyncio.sleep(0.01)
            active -= 1

        limited = RequestCapacity(app, capacity=3)
        scope = {"type": "http", "path": "/api/v1/auth/me"}
        try:
            await limited(dict(scope, fail=True), None, None)
        except ValueError:
            pass
        await asyncio.gather(*(limited(scope, None, None) for _ in range(50)))
        assert peak == 3 and active == 0

    asyncio.run(scenario())


def test_api_releases_capacity_after_unauthenticated_requests():
    import httpx
    from app.main import app

    async def scenario():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            responses = await asyncio.wait_for(asyncio.gather(*(
                client.get("/api/v1/contacts/") for _ in range(60)
            )), timeout=10)
            assert all(response.status_code == 401 for response in responses)
            ready = await client.get("/health/ready")
            assert ready.status_code == 200

    asyncio.run(scenario())
