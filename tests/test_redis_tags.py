"""Real Redis 7.4 T2b qualification; isolated disposable loopback DB15."""

import asyncio
import os
import sys
from typing import Any, Dict
from urllib.parse import urlsplit

import httpx
import pytest
from fastapi import Depends, FastAPI
from starlette.requests import Request

from fastapi_cache import CacheConfig, CacheHandle
from fastapi_cache.app import _physical_key
from fastapi_cache.decorator import cache

ROOT = "__fastapi_cache_tags_v1__"
APP = "__fastapi_cache_app_v1__:t2b"
TAG = ("products", "stock")


def _modules() -> Any:
    redis = pytest.importorskip("redis")
    if redis.__version__ != "5.2.1":
        pytest.skip("Requires exact qualified redis-py 5.2.1")
    from fastapi_cache.backends import _redis_tags
    from fastapi_cache.backends.redis import RedisBackend
    return redis, _redis_tags, RedisBackend


def _url() -> str:
    url = os.environ.get("T2B_TAGS_URL")
    if not url:
        if os.environ.get("REQUIRE_TAG_TRANSPORT") == "1":
            pytest.fail("T2B_TAGS_URL required")
        pytest.skip("Dedicated Redis tag service not configured")
    parsed = urlsplit(url)
    if (
        parsed.scheme != "redis" or parsed.hostname != "127.0.0.1"
        or parsed.port is None or parsed.path != "/15"
        or parsed.username or parsed.password or parsed.query or parsed.fragment
    ):
        pytest.fail("Use disposable loopback Redis DB15")
    assert url is not None
    return url


async def _clean(client: Any) -> None:
    # Only keys owned by this suite; never flush any database.
    for pattern in (ROOT + ":*", APP + "*", "t2b-raw:*"):
        keys = [key async for key in client.scan_iter(match=pattern)]
        if keys:
            await client.delete(*keys)


def _key(backend: Any, logical: str = "one", namespace: str = "catalog",
         scope: str = "t2b", tags: Any = TAG) -> str:
    return _physical_key(CacheConfig(backend, scope_id=scope), namespace, logical, tags)


async def _put(backend: Any, key: str, tags: Any = TAG, value: bytes = b"value", expire: int = 60) -> None:
    _, _, ticket = await backend._tag_lookup(key, tags, refresh=True)
    assert ticket is not None
    try:
        assert await backend._tag_store(ticket, value, expire)
    finally:
        await backend._tag_release(ticket)


def _scope(key: str) -> str:
    return key.rsplit(":", 2)[0]


def _ns(key: str) -> str:
    return key.rsplit(":", 1)[0]


async def _run(scenario: Any) -> None:
    redis, _, backend_cls = _modules()
    url = _url()
    a = redis.asyncio.Redis.from_url(url, socket_timeout=5)
    b = redis.asyncio.Redis.from_url(url, socket_timeout=5)
    try:
        await _clean(a)
        await scenario(a, backend_cls(a, enable_tags=True), backend_cls(b, enable_tags=True))
    finally:
        await _clean(a)
        await a.aclose()
        await b.aclose()


def test_real_tag_identity_fence_and_raw_operations() -> None:
    async def scenario(client: Any, a: Any, b: Any) -> None:
        k = _key(a)
        other = _key(a, namespace="other")
        foreign = _key(a, scope="t2b-other")
        plain = _key(a, tags=())
        await a.set(plain, b"ordinary")
        assert await a.get_with_ttl(plain) == (-1, b"ordinary")
        assert await a.get(plain) == b"ordinary"
        assert await b._tag_invalidate(_scope(k), _ns(k), TAG) == 0
        await a.set("t2b-raw:one", b"ordinary", 30)
        await client.set(b"t2b-raw:\xff", b"binary")
        assert await a.get("t2b-raw:one") == b"ordinary"
        assert (await a.get_with_ttl("t2b-raw:one"))[1] == b"ordinary"
        await _put(a, k)
        await _put(a, other)
        await _put(b, foreign)
        ttl, value, ticket = await b._tag_lookup(k, TAG)
        assert 0 < ttl <= 60
        assert value == b"value"
        assert ticket is None
        assert await b.get(k) == b"value"
        assert (await b.get_with_ttl(k))[1] == b"value"
        _, _, before = await a._tag_lookup(other, TAG, refresh=True)
        _, _, foreign_ticket = await b._tag_lookup(foreign, TAG, refresh=True)
        assert before is not None
        assert foreign_ticket is not None
        assert await b._tag_invalidate(_scope(k), _ns(k), TAG) == 1
        assert not await a._tag_store(before, b"stale", 60)
        assert await b._tag_store(foreign_ticket, b"new", 60)
        await a._tag_release(before)
        await b._tag_release(foreign_ticket)
        assert await a.get(k) is None
        assert await a.get(other) == b"value"
        assert await a.get(foreign) == b"new"
        assert await a.get(plain) == b"ordinary"
        assert await b._tag_invalidate(_scope(k), _ns(k), TAG) == 0
        await _put(a, k, value=b"")
        assert (await b._tag_lookup(k, TAG))[1] == b""
        await b.set(k, b"raw", 60)
        assert await a.get(k) == b"raw"
        _, hit, raw_ticket = await a._tag_lookup(k, TAG)
        assert hit is None
        assert raw_ticket is not None
        await a._tag_release(raw_ticket)
        assert await b.clear(key=k) == 1
        assert await b.clear(key=k) == 0
        await _put(a, k)
        _, _, active = await a._tag_lookup(k, TAG, refresh=True)
        assert active is not None
        assert await b.clear() == 0
        assert not await a._tag_store(active, b"stale", 60)
        await a._tag_release(active)
        assert await b.get(k) == b"value"
        assert await b.clear(namespace=_ns(k)) == 2
        assert await b.get(k) is None
        assert await b.get(plain) is None
        assert await b.get(other) == b"value"
        assert await b.clear(namespace=_scope(other)) == 1
        assert await b.get(foreign) == b"new"
        assert await b.clear(namespace="t2b-raw") == 2
        assert await client.hget(ROOT + ":control", "tickets") == b"0"

    asyncio.run(_run(scenario))


def test_real_expiry_and_incarnation_loss() -> None:
    async def scenario(client: Any, a: Any, b: Any) -> None:
        key = _key(a)
        await _put(a, key, expire=1)
        # Use a server-time barrier, not an assumed network delay.
        for _ in range(20):
            if 0 < await client.pttl(key) < 1000:
                break
            await asyncio.sleep(0.005)
        # Subsecond entries must not be served as HTTP hits.
        _, hit, ticket = await a._tag_lookup(key, TAG)
        assert hit is None
        assert ticket is not None
        await a._tag_release(ticket)
        for _ in range(100):
            if await client.pttl(key) == -2:
                break
            await asyncio.sleep(0.02)
        assert await client.pttl(key) == -2
        assert await b._tag_invalidate(_scope(key), _ns(key), TAG) == 0
        assert await client.hlen(ROOT + ":entries") == 1
        await _put(a, key)
        _, _, ticket = await a._tag_lookup(key, TAG, refresh=True)
        assert ticket is not None
        _, mod, _ = _modules()
        # Model complete idle-family expiration while an orphan physical
        # string survives (external fault). It must never become a hit.
        await client.delete(*mod.KEYS)
        assert await b.get(key) is None
        _, hit, new = await b._tag_lookup(key, TAG)
        assert hit is None
        assert new is not None
        assert new.incarnation != ticket.incarnation
        assert not await a._tag_store(ticket, b"stale", 60)
        assert await b._tag_store(new, b"fresh", 60)
        assert await a.get(key) == b"fresh"

    asyncio.run(_run(scenario))


@pytest.mark.parametrize("fault", ["dirty", "missing", "wrongtype", "nonce", "reverse", "deadline"])
def test_real_integrity_failure_never_serves_or_reports_success(fault: str) -> None:
    async def scenario(client: Any, a: Any, b: Any) -> None:
        key = _key(a)
        await _put(a, key)
        if fault == "dirty":
            await client.hset(ROOT + ":control", "health", "dirty")
        elif fault == "missing":
            await client.delete(ROOT + ":tickets")
        elif fault == "wrongtype":
            await client.set(ROOT + ":expiry", b"bad")
        elif fault == "nonce":
            await client.set(key, b"wrong", ex=60)
        elif fault == "reverse":
            await client.zrem(ROOT + ":reverse", _ns(key) + "|products|" + key)
        else:
            await client.pexpire(ROOT + ":entries", 1000)
        from redis.exceptions import ResponseError
        with pytest.raises(ResponseError, match="integrity"):
            await b._tag_lookup(key, TAG)
        with pytest.raises(ResponseError, match="integrity"):
            await b._tag_invalidate(_scope(key), _ns(key), TAG)
        with pytest.raises(ResponseError, match="integrity"):
            await b.get(key)

    asyncio.run(_run(scenario))


@pytest.mark.parametrize("stage", ["dirty", "index", "payload", "ready"])
def test_real_script_partial_execution(stage: str) -> None:
    async def scenario(client: Any, a: Any, b: Any) -> None:
        from redis.exceptions import ResponseError
        _, mod, _ = _modules()
        key = _key(a)
        _, _, ticket = await a._tag_lookup(key, TAG)
        assert ticket is not None
        from fastapi_cache.backends._redis_tag_scripts import SCRIPT
        markers = {
            "dirty": "begin(expires+120000); apply()\n    redis.call('HSET',E,key",
            "index": "ec=ec+1; mc=mc+#names; bc=bc+#payload",
            "payload": "    finish()\n    return 1\nelseif op=='release'",
            "ready": "    redis.call('HSET',C,'health','ready')",
        }
        marker = markers[stage]
        assert marker in SCRIPT
        if stage == "dirty":
            changed = SCRIPT.replace(marker, "begin(expires+120000); error('injected failure'); apply()\n    redis.call('HSET',E,key", 1)
        else:
            changed = SCRIPT.replace(marker, "error('injected failure')\n" + marker, 1)
        with pytest.raises(ResponseError, match="injected failure"):
            await a._tags.transport.eval_once(changed, mod.KEYS, [
                "store", "a" * 32, ticket.token, key, _ns(key), _scope(key),
                ",".join(TAG), 60, b"value", ticket.incarnation,
            ])
        assert await client.hget(ROOT + ":control", "health") == b"dirty"
        with pytest.raises(ResponseError, match="integrity"):
            await b._tag_lookup(key, TAG)
        with pytest.raises(ResponseError, match="integrity"):
            await b._tag_invalidate(_scope(key), _ns(key), TAG)
        await a._tag_release(ticket)  # best effort, not a masked error

    asyncio.run(_run(scenario))


def test_real_limits_and_expired_ticket() -> None:
    async def scenario(client: Any, a: Any, b: Any) -> None:
        key = _key(a)
        tickets = []
        for _ in range(1024):
            _, _, ticket = await a._tag_lookup(key, TAG, refresh=True)
            assert ticket is not None
            tickets.append(ticket)
        assert await b._tag_lookup(key, TAG, refresh=True) == (0, None, None)
        assert not await a._tag_store(tickets[0], b"x" * 262145, 60)
        with pytest.raises(ValueError, match="backend limit"):
            await a._tag_store(tickets[0], b"value", 3601)
        # Move a single ticket's deadline to the past consistently, with
        # the same incarnation and membership; no 120-second test sleep.
        t = tickets[0]
        now = await client.time()
        deadline = now[0] * 1000 + now[1] // 1000 - 1
        record = await client.hget(ROOT + ":tickets", t.token)
        assert record is not None
        await client.hset(ROOT + ":tickets", t.token, record.rsplit(b"|", 1)[0] + b"|" + str(deadline).encode())
        await client.zadd(ROOT + ":ticket-expiry", {t.token: deadline})
        assert not await a._tag_store(t, b"stale", 60)
        _, _, replacement = await b._tag_lookup(key, TAG, refresh=True)
        assert replacement is not None
        assert await client.hget(ROOT + ":control", "tickets") == b"1024"
        assert await b._tag_invalidate(_scope(key), _ns(key), TAG) == 0
        assert not await a._tag_store(tickets[-1], b"stale", 60)
        assert await client.hget(ROOT + ":control", "tickets") == b"0"

    asyncio.run(_run(scenario))


def _builder(*args: Any, **kwargs: Any) -> str:
    return "logical"


def _dependency() -> object:
    return object()


def test_real_http_fences_k1_vary_auth_and_cleanup() -> None:
    async def scenario(client: Any, a: Any, b: Any) -> None:
        app, other = FastAPI(), FastAPI()
        h = CacheHandle(CacheConfig(a, scope_id="t2b", expire=60))
        h2 = CacheHandle(CacheConfig(b, scope_id="t2b", expire=60))
        entered, resume = asyncio.Event(), asyncio.Event()
        calls: Dict[str, int] = {"value": 0, "filter": 0}

        @app.get("/value")
        @cache(scope="app", tags=TAG, key_builder=_builder)
        async def value() -> int:
            calls["value"] += 1
            entered.set()
            await resume.wait()
            return calls["value"]

        @app.get("/filter")
        @cache(scope="app", tags=("filter",), exclude_params=("db",), vary_headers=("X-Region",))
        async def filtered(number: int, db: object = Depends(_dependency)) -> int:
            calls["filter"] += 1
            return number

        def identity(*args: Any, **kwargs: Any) -> str:
            return kwargs["request"].headers["X-Identity"]

        @app.get("/private")
        @cache(scope="app", tags=("private",), key_builder=identity, cache_authenticated=True)
        async def private(request: Request) -> str:
            return request.headers["X-Identity"]

        @app.get("/bad-ttl")
        @cache(scope="app", tags=TAG, expire=3601)
        async def bad_ttl() -> int:
            raise AssertionError("must reject TTL")

        await h.start(app)
        await h2.start(other)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as http:
            task = asyncio.create_task(http.get("/value", headers={"If-None-Match": "*"}))
            await asyncio.wait_for(entered.wait(), 5)
            assert await h2.invalidate_tags("products") == 0
            resume.set()
            result = await task
            assert result.status_code == 200
            assert result.json() == 1
            assert "ETag" not in result.headers
            assert "no-store" in result.headers["Cache-Control"]
            result = await http.get("/value")
            assert result.headers["X-FastAPI-Cache"] == "MISS"
            hit = await http.get("/value", headers={"If-None-Match": result.headers["ETag"]})
            assert hit.status_code == 304
            assert (await http.get("/value", headers={"Cache-Control": "no-cache"})).json() == 3
            for region in ("east", "west"):
                assert (await http.get("/filter?number=1", headers={"X-Region": region})).headers["X-FastAPI-Cache"] == "MISS"
                assert (await http.get("/filter?number=1", headers={"X-Region": region})).headers["X-FastAPI-Cache"] == "HIT"
            assert "X-FastAPI-Cache" not in (await http.get("/filter?number=1", headers={"Authorization": "Bearer demo"})).headers
            for name in ("one", "two"):
                headers = {"Authorization": "Bearer demo", "X-Identity": name}
                assert (await http.get("/private", headers=headers)).json() == name
                hit = await http.get("/private", headers=headers)
                assert hit.headers["X-FastAPI-Cache"] == "HIT"
                assert hit.headers["Cache-Control"] == "private, no-store"
            with pytest.raises(ValueError, match="backend limit"):
                await http.get("/bad-ttl")
            assert await h2.invalidate_tags("filter") == 2
            assert await h2.invalidate_tags("private") == 2
        assert await client.hget(ROOT + ":control", "tickets") == b"0"
        await h.aclose()
        await h2.aclose()

    asyncio.run(_run(scenario))


def test_opt_in_validation_and_reply_guards() -> None:
    redis, mod, backend_cls = _modules()

    async def verify() -> None:
        client = redis.asyncio.Redis(socket_timeout=1)
        try:
            with pytest.raises(ValueError, match="bool"):
                backend_cls(client, enable_tags=1)
            backend = backend_cls(client)
            with pytest.raises(ValueError, match="disabled"):
                backend._tag_support()
            backend = backend_cls(client, enable_tags=True)
            for op in (backend.get, backend.get_with_ttl):
                with pytest.raises(ValueError, match="Reserved"):
                    await op(ROOT)
            with pytest.raises(ValueError, match="Reserved"):
                await backend.set(ROOT, b"x")
            with pytest.raises(ValueError, match="Reserved"):
                await backend.clear(namespace=ROOT)
            with pytest.raises(ValueError, match="Reserved"):
                await backend.clear(key=ROOT)
            with pytest.raises(ValueError, match="Reserved"):
                await backend.set(_key(backend), mod.MAGIC)
            with pytest.raises(ValueError, match="ticket"):
                await backend._tag_store(object(), b"x", 60)
            for reply in (None, [0], [-2, None], [0, "bad"]):
                with pytest.raises(RuntimeError, match="reply"):
                    mod._read(reply)
            for count_reply in (None, -1, 2):
                with pytest.raises(RuntimeError, match="reply"):
                    mod._RedisTags._count(count_reply, 1)
        finally:
            await client.aclose()

    asyncio.run(verify())


def test_real_http_cancellation_and_degraded_read() -> None:
    async def scenario(client: Any, a: Any, b: Any) -> None:
        app = FastAPI()
        handle = CacheHandle(CacheConfig(a, scope_id="t2b", expire=60))
        entered, resume = asyncio.Event(), asyncio.Event()

        @app.get("/value")
        @cache(scope="app", tags=TAG, key_builder=_builder)
        async def value() -> int:
            entered.set()
            await resume.wait()
            return 1

        await handle.start(app)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as http:
            task = asyncio.create_task(http.get("/value"))
            await asyncio.wait_for(entered.wait(), 5)
            assert await client.hget(ROOT + ":control", "tickets") == b"1"
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
            assert await client.hget(ROOT + ":control", "tickets") == b"0"
            resume.set()
            await client.hset(ROOT + ":control", "health", "dirty")
            result = await http.get("/value", headers={"If-None-Match": "*"})
            assert result.status_code == 200
            assert result.json() == 1
            assert "ETag" not in result.headers
            assert "no-store" in result.headers["Cache-Control"]
        await handle.aclose()

    asyncio.run(_run(scenario))


def test_real_noeviction_oom_does_not_register() -> None:
    async def scenario(client: Any, a: Any, b: Any) -> None:
        from redis.exceptions import ResponseError

        key = _key(a)
        _, _, ticket = await a._tag_lookup(key, TAG)
        assert ticket is not None
        original = (await client.config_get("maxmemory")).get("maxmemory")
        # Redis-py CONFIG GET response callbacks return string keys even
        # for binary connections; use explicit numeric conversion.
        if original is None:
            original = (await client.config_get("maxmemory"))[b"maxmemory"]
        try:
            await client.config_set("maxmemory", 1)
            with pytest.raises(ResponseError, match="(?i)(oom|maxmemory)"):
                await a._tag_store(ticket, b"new", 60)
        finally:
            await client.config_set("maxmemory", int(original))
        assert await client.get(key) is None
        # Reconcile only if the script never marked dirty. Otherwise
        # explicit invalidation must fail rather than fabricate success.
        state = await client.hget(ROOT + ":control", "health")
        if state == b"ready":
            assert await b._tag_invalidate(_scope(key), _ns(key), TAG) == 0
        else:
            assert state == b"dirty"
            with pytest.raises(ResponseError, match="integrity"):
                await b._tag_invalidate(_scope(key), _ns(key), TAG)

    asyncio.run(_run(scenario))


def test_real_entry_membership_and_byte_budgets() -> None:
    async def scenario(client: Any, a: Any, b: Any) -> None:
        # Drive the real global caps through the same public transport,
        # with small bounded batches of independent concurrent admissions.
        tags = tuple("tag-" + str(i) for i in range(8))
        async def fill(i: int) -> None:
            await _put(a, _key(a, logical=str(i), tags=tags), tags=tags, expire=3600)

        for start in range(0, 4096, 32):
            await asyncio.gather(*(fill(i) for i in range(start, start + 32)))
        key = _key(b, "overflow", tags=tags)
        _, _, ticket = await b._tag_lookup(key, tags)
        assert ticket is not None
        assert not await b._tag_store(ticket, b"x", 60)
        await b._tag_release(ticket)
        assert await client.hget(ROOT + ":control", "entries") == b"4096"
        assert await client.hget(ROOT + ":control", "members") == b"32768"
        assert await b._tag_invalidate(_scope(key), _ns(key), tags) == 4096
        assert await client.hget(ROOT + ":control", "members") == b"0"
        assert await client.hget(ROOT + ":control", "bytes") == b"0"
        assert await client.hget(ROOT + ":control", "tickets") == b"0"
        # 256 * 256 KiB = 64 MiB. A distinct entry cannot exceed the
        # global payload budget; invalidation frees it exactly.
        value = b"x" * 262144
        for i in range(256):
            await _put(a, _key(a, "bytes-" + str(i)), value=value, expire=3600)
        key = _key(b, "byte-overflow")
        _, _, ticket = await b._tag_lookup(key, TAG)
        assert ticket is not None
        assert not await b._tag_store(ticket, b"x", 60)
        await b._tag_release(ticket)
        assert await client.hget(ROOT + ":control", "bytes") == b"67108864"
        assert await b._tag_invalidate(_scope(key), _ns(key), TAG) == 256
        assert await client.hget(ROOT + ":control", "bytes") == b"0"

    asyncio.run(_run(scenario))


def test_lookup_reply_validation(monkeypatch: pytest.MonkeyPatch) -> None:
    redis, mod, backend_cls = _modules()

    async def verify() -> None:
        client = redis.asyncio.Redis(socket_timeout=1)
        try:
            backend = backend_cls(client, enable_tags=True)
            for reply in (None, [0, None], [0, None, b"bad"], [1, b"x", b"a" * 32]):
                async def answer(*args: Any, _reply: Any = reply, **kwargs: Any) -> Any:
                    return _reply
                with monkeypatch.context() as patch:
                    patch.setattr(backend._tags, "_call", answer)
                    with pytest.raises(RuntimeError, match="reply"):
                        await backend._tag_lookup(_key(backend), TAG)
        finally:
            await client.aclose()

    asyncio.run(verify())


def test_real_cross_process_fence_and_registration() -> None:
    async def scenario(client: Any, a: Any, b: Any) -> None:
        key = _key(a)
        _, _, ticket = await a._tag_lookup(key, TAG)
        assert ticket is not None
        child = """
import asyncio
import sys
from redis.asyncio import Redis
from fastapi_cache.backends.redis import RedisBackend

async def main():
    redis = Redis.from_url(sys.argv[1], socket_timeout=5)
    backend = RedisBackend(redis, enable_tags=True)
    key = sys.argv[2]
    tags = ('products', 'stock')
    try:
        assert await backend._tag_invalidate(key.rsplit(':', 2)[0], key.rsplit(':', 1)[0], tags) == 0
        _, _, ticket = await backend._tag_lookup(key, tags)
        assert ticket is not None
        assert await backend._tag_store(ticket, b'child', 60)
    finally:
        await redis.aclose()

asyncio.run(main())
"""
        process = await asyncio.create_subprocess_exec(  # noqa: S603
            sys.executable, "-c", child, _url(), key,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
        )
        try:
            stdout, stderr = await asyncio.wait_for(process.communicate(), 30)
        except asyncio.TimeoutError:
            process.kill()
            await process.communicate()
            raise
        assert process.returncode == 0, (stdout, stderr)
        assert not await a._tag_store(ticket, b"stale", 60)
        assert await b.get(key) == b"child"
        assert await client.hget(ROOT + ":control", "tickets") == b"0"

    asyncio.run(_run(scenario))


@pytest.mark.parametrize("stage", ["before-dirty", "bootstrap", "expiry"])
def test_real_bootstrap_and_deadline_failure(stage: str) -> None:
    async def scenario(client: Any, a: Any, b: Any) -> None:
        from redis.exceptions import ResponseError

        from fastapi_cache.backends._redis_tag_scripts import KEYS, SCRIPT

        key = _key(a)
        markers = {
            "before-dirty": "        redis.call('HSET',C,'schema','1','inc',inc,'health','dirty',",
            "bootstrap": "        check(redis.call('PEXPIREAT',C,deadline)==1)",
            "expiry": "    for _,k in ipairs(KEYS) do check(redis.call('PEXPIREAT',k,deadline)==1) end",
        }
        marker = markers[stage]
        assert marker in SCRIPT
        changed = SCRIPT.replace(marker, "error('injected failure')\n" + marker, 1)
        with pytest.raises(ResponseError, match="injected failure"):
            await a._tags.transport.eval_once(changed, KEYS, [
                "lookup", "a" * 32, "b" * 32, key, _ns(key), _scope(key),
                ",".join(TAG), 0, b"",
            ])
        assert await client.get(key) is None
        if stage == "before-dirty":
            assert not await client.exists(*KEYS)
            _, _, ticket = await b._tag_lookup(key, TAG)
            assert ticket is not None
            await b._tag_release(ticket)
        else:
            assert await client.hget(ROOT + ":control", "health") == b"dirty"
            with pytest.raises(ResponseError, match="integrity"):
                await b._tag_lookup(key, TAG)
            with pytest.raises(ResponseError, match="integrity"):
                await b._tag_invalidate(_scope(key), _ns(key), TAG)

    asyncio.run(_run(scenario))


def test_real_empty_family_expiration_and_new_incarnation() -> None:
    async def scenario(client: Any, a: Any, b: Any) -> None:
        from fastapi_cache.backends._redis_tag_scripts import KEYS

        key = _key(a)
        _, _, first = await a._tag_lookup(key, TAG)
        assert first is not None
        await a._tag_release(first)
        deadlines = [await client.pexpiretime(k) for k in KEYS]
        assert len(set(deadlines)) == 1
        now = await client.time()
        ms = now[0] * 1000 + now[1] // 1000
        assert 0 < deadlines[0] - ms <= 240000
        assert await client.hget(ROOT + ":control", "tickets") == b"0"
        # Accelerate only an empty family in the disposable DB. This
        # exercises actual Redis expiration/recreation, not the full
        # production idle horizon or arbitrary administrator mutation.
        deadline = ms + 100
        await client.hset(ROOT + ":control", "deadline", deadline)
        for k in KEYS:
            await client.pexpireat(k, deadline)
        for _ in range(100):
            if not await client.exists(*KEYS):
                break
            await asyncio.sleep(0.02)
        assert not await client.exists(*KEYS)
        _, _, second = await b._tag_lookup(key, TAG)
        assert second is not None
        assert second.incarnation != first.incarnation
        assert not await a._tag_store(first, b"old", 60)
        assert await b._tag_store(second, b"new", 60)

    asyncio.run(_run(scenario))
