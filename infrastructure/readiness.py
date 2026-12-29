"""Exercise synthetic, pre-authenticated sessions only inside smoke.py's disposable network."""
import asyncio
from collections import Counter
import json
import math
from time import perf_counter
from uuid import uuid4


def assess(times, errors):
    if not times:
        return {"pass": False}
    ordered = sorted(times)
    p95 = ordered[math.ceil(len(times) * .95) - 1]
    return {"requests": len(times), "errors": errors, "p95_s": round(p95, 3),
            "pass": p95 <= 2 and errors / len(times) < .01}


def valid_response(route, data, uid):
    if route == "auth/me":
        return isinstance(data, dict) and data.get("id") == uid
    if route == "contacts/":
        return isinstance(data, list) and len(data) == 1 and data[0].get("full_name") == uid
    return route == "campaigns/" and data == []


def seed():
    from app.core.database import SessionLocal, engine
    from app.core.jwt import create_access_token
    from app.models.user import User
    from app.models.contact import Contact
    from sqlalchemy import insert, select
    import os
    if (os.getenv("ISOLATED_LOAD") != "yes" or engine.url.database != "smoke"
            or engine.url.host != "postgres" or engine.url.username != "smoker"):
        raise SystemExit("Run only via smoke.py --load")
    ids = [uuid4() for _ in range(2000)]
    with SessionLocal() as db:
        if db.scalar(select(User.id).limit(1)):
            raise SystemExit("Expected an empty test database")
        db.execute(insert(User), [dict(id=i, email=f"{i}@example.org", full_name=str(i),
                                       hashed_password="disabled") for i in ids])
        db.execute(insert(Contact), [dict(user_id=i, full_name=str(i),
                                           phone_number=f"+918{n:09}") for n,i in enumerate(ids)])
        db.commit()
    return [(str(i), create_access_token(str(i))) for i in ids]


async def exercise(users):
    import httpx
    from contextlib import AsyncExitStack
    routes = ["auth/me", "contacts/", "campaigns/"]
    samples = {r: [] for r in routes}
    errors = {r: Counter() for r in routes}
    active = peak = 0
    start = asyncio.Event()
    async with AsyncExitStack() as stack:
        pools = [await stack.enter_async_context(httpx.AsyncClient(
            base_url="http://web/api/v1/", headers={"Host": "test.invalid"},
            trust_env=False, timeout=20, limits=httpx.Limits(max_connections=50)))
            for _ in range(math.ceil(len(users)/50))]

        async def session(i, uid, token):
            nonlocal active, peak
            await start.wait()
            for route in routes:
                begin = perf_counter()
                active += 1
                peak = max(peak, active)
                try:
                    response = await pools[i//50].get(route, headers={"Authorization": "Bearer "+token})
                    if response.status_code != 200:
                        errors[route][str(response.status_code)] += 1
                    elif not valid_response(route, response.json(), uid):
                        errors[route]["unexpected_data"] += 1
                except (httpx.HTTPError, ValueError) as exc:
                    errors[route][type(exc).__name__] += 1
                finally:
                    samples[route].append(perf_counter()-begin)
                    active -= 1

        tasks = [asyncio.create_task(session(i,*pair)) for i,pair in enumerate(users)]
        await asyncio.sleep(0)
        begin = perf_counter()
        start.set()
        await asyncio.wait_for(asyncio.gather(*tasks), timeout=120)
        elapsed = perf_counter() - begin
    result = {r: dict(assess(samples[r],sum(errors[r].values())), details=errors[r]) for r in routes}
    print(json.dumps(dict(users=len(users), peak_client_requests=peak,
                          seconds=round(elapsed,2), routes=result)), flush=True)
    if any(e["unexpected_data"] for e in errors.values()):
        raise RuntimeError("Unexpected response data")
    return all(v["pass"] for v in result.values())


if __name__ == "__main__":
    users = seed()
    passed = True
    for size in (50, 500, 2000):
        passed = asyncio.run(exercise(users[:size])) and passed
    raise SystemExit(0 if passed else 1)
