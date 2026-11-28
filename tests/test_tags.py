"""T1b local public integration. All requests are in-process ASGI."""

import asyncio
import hashlib
import threading
from typing import Any, Dict, List

import httpx
import pytest
from fastapi import Depends, FastAPI
from starlette.requests import Request

from fastapi_cache import (
    CacheConfig,
    CacheFailurePolicy,
    CacheHandle,
    CacheScopeError,
)
from fastapi_cache.app import _physical_key
from fastapi_cache.backends import inmemory
from fastapi_cache.backends.inmemory import (
    InMemoryBackend,
    _TagLoopError,
    _TagTicket,
)
from fastapi_cache.coder import JsonCoder
from fastapi_cache.decorator import cache
from fastapi_cache.tags import normalize_tags, tagged_digest


def _client(app: FastAPI) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://app.test")


def _constant(*args: Any, **kwargs: Any) -> str:
    return "logical"


def _service() -> object:
    return object()


def test_tag_validation_and_key_domains() -> None:
    for bad in ("tag", b"tag", 123, {"a"}, {"a": 1}):
        with pytest.raises(TypeError):
            normalize_tags(bad)  # type: ignore[arg-type]
    for invalid_tags in ([""], ["UP"], ["a:b"], ["é"], ["a" * 65], ["a", "a"], [1], ["a"] * 9):
        with pytest.raises(ValueError, match="Invalid cache tag"):
            normalize_tags(invalid_tags)  # type: ignore[arg-type]
    assert normalize_tags(None) == normalize_tags([]) == ()
    assert normalize_tags(["stock", "products"]) == ("products", "stock")
    with pytest.raises(CacheScopeError):
        cache(tags=["products"], expire=30)
    for expire in (0, -1, True, 1.5):
        with pytest.raises(ValueError, match="positive integer TTL"):
            cache(scope="app", tags=["a"], expire=expire)  # type: ignore[arg-type]

    class Text(str):
        pass

    with pytest.raises(CacheScopeError):
        cache(scope="app", tags=["a"], namespace=Text("a"))
    with pytest.raises(ValueError, match="Invalid cache tag"):
        normalize_tags([Text("a")])

    config = CacheConfig(InMemoryBackend(max_entries=10), scope_id="a")
    tagged = _physical_key(config, "", "logical", ("a",))
    plain = _physical_key(config, "", "logical")
    assert tagged != plain
    assert tagged.split(":")[:3] == plain.split(":")[:3]
    logical_digest = hashlib.sha256(b"logical").hexdigest()
    assert plain.split(":")[-1] == logical_digest
    assert tagged.split(":")[-1] == tagged_digest(logical_digest, ("a",))
    expected = hashlib.sha256(
        b"\xfffastapi-cache-tags-v1\0" + ('["' + logical_digest + '",["a"]]').encode("ascii")
    ).hexdigest()
    assert tagged.split(":")[-1] == expected
    assert tagged != _physical_key(config, "", "logical", ("b",))
    assert tagged != _physical_key(config, "", '["logical",["a"]]')
    with pytest.raises(CacheScopeError):
        _physical_key(config, "", "\ud800", ("a",))


def test_http_identity_union_refresh_and_scoped_clear() -> None:
    async def verify() -> None:
        backend = InMemoryBackend(max_entries=20)
        app, other = FastAPI(), FastAPI()
        counts: Dict[str, int] = {}

        def route(target: FastAPI, path: str, name: str, **options: Any) -> None:
            @target.get(path)
            @cache(scope="app", key_builder=_constant, **options)
            async def endpoint() -> Dict[str, Any]:
                counts[name] = counts.get(name, 0) + 1
                return {"name": name, "count": counts[name]}

        route(app, "/plain", "plain", tags=[])
        route(app, "/tagged", "tagged", tags=["stock", "products"])
        route(app, "/same", "same", tags=["products", "stock"])
        route(app, "/different", "different", tags=["stock"])
        route(app, "/namespace", "namespace", namespace="catalog", tags=["stock"])
        route(other, "/tagged", "foreign", tags=["stock", "products"])
        first = CacheHandle(CacheConfig(backend, scope_id="a", expire=60))
        second = CacheHandle(CacheConfig(backend, scope_id="b", expire=60))
        await first.start(app)
        await second.start(other)
        async with _client(app) as client, _client(other) as foreign:
            assert (await client.get("/plain")).json()["name"] == "plain"
            original = await client.get("/tagged")
            assert original.headers["X-FastAPI-Cache"] == "MISS"
            assert (await client.get("/same")).json() == original.json()
            assert (await client.get("/different")).json()["name"] == "different"
            assert (await client.get("/namespace")).json()["name"] == "namespace"
            assert (await foreign.get("/tagged")).json()["name"] == "foreign"
            conditional = await client.get("/tagged", headers={"If-None-Match": original.headers["ETag"]})
            assert conditional.status_code == 304
            refreshed = await client.get("/tagged", headers={"Cache-Control": "no-cache"})
            assert refreshed.json()["count"] == 2
            assert (await client.get("/tagged")).json()["count"] == 2
            assert await first.invalidate_tags("products", "stock") == 2
            assert await first.invalidate_tags("stock") == 0
            assert (await client.get("/plain")).headers["X-FastAPI-Cache"] == "HIT"
            assert (await client.get("/namespace")).headers["X-FastAPI-Cache"] == "HIT"
            assert (await foreign.get("/tagged")).headers["X-FastAPI-Cache"] == "HIT"
            assert (await client.get("/tagged")).headers["X-FastAPI-Cache"] == "MISS"
            assert await first.invalidate_tags("stock", namespace="catalog") == 1
            assert await first.clear(namespace="") == 2
            assert (await foreign.get("/tagged")).headers["X-FastAPI-Cache"] == "HIT"
        assert not backend._tag_tickets
        await first.aclose()
        await second.aclose()

    asyncio.run(verify())


def test_filter_vary_and_auth_bypass() -> None:
    async def verify() -> None:
        backend = InMemoryBackend(max_entries=10)
        app = FastAPI()
        handle = CacheHandle(CacheConfig(backend, scope_id="a", expire=60))
        calls: List[object] = []

        @app.get("/value")
        @cache(handle=handle, tags=["a"], exclude_params=["db"], vary_headers=["X-Region"])
        async def value(number: int, db: object = Depends(_service)) -> int:
            calls.append(db)
            return number

        @app.get("/request")
        @cache(scope="app", tags=["a"])
        async def explicit(request: Request) -> str:
            return request.headers.get("X-Region", "")

        await handle.start(app)
        async with _client(app) as client:
            for region in ("east", "west"):
                result = await client.get("/value?number=1", headers={"X-Region": region})
                assert result.headers["X-FastAPI-Cache"] == "MISS"
                assert (await client.get("/value?number=1", headers={"X-Region": region})).headers["X-FastAPI-Cache"] == "HIT"
            assert len(calls) == 2
            assert "X-FastAPI-Cache" not in (await client.get("/value?number=1", headers={"Authorization": "Bearer dummy"})).headers
            assert len(calls) == 3
            assert (await client.get("/request", headers={"X-Region": "east"})).json() == "east"
            assert (await client.get("/request", headers={"X-Region": "west"})).json() == "west"
            assert await handle.invalidate_tags("a") == 2
        assert not backend._tag_tickets
        await handle.aclose()

    asyncio.run(verify())


@pytest.mark.parametrize("operation", ["invalidate", "namespace", "app", "raw"])
def test_fenced_http_miss_never_emits_validator(operation: str) -> None:
    async def verify() -> None:
        app = FastAPI()
        backend = InMemoryBackend(max_entries=10)
        handle = CacheHandle(CacheConfig(backend, scope_id="a", expire=60))
        admitted, release = asyncio.Event(), asyncio.Event()
        calls: List[int] = []

        @app.get("/value")
        @cache(scope="app", tags=["a"])
        async def value() -> int:
            calls.append(1)
            admitted.set()
            await release.wait()
            return len(calls)

        await handle.start(app)
        async with _client(app) as client:
            task = asyncio.create_task(client.get("/value", headers={"If-None-Match": "*"}))
            await admitted.wait()
            try:
                if operation == "invalidate":
                    assert await handle.invalidate_tags("a") == 0
                elif operation == "namespace":
                    assert await handle.clear(namespace="") == 0
                elif operation == "app":
                    assert await handle.clear() == 0
                else:
                    assert await backend.clear() == 0
            finally:
                release.set()
            result = await task
            assert result.status_code == 200
            assert result.json() == 1
            assert "ETag" not in result.headers
            assert "no-store" in result.headers["Cache-Control"]
            assert not backend._tag_tickets
            assert not backend._store
            assert (await client.get("/value")).json() == 2
            assert (await client.get("/value")).json() == 2
        await handle.aclose()

    asyncio.run(verify())


@pytest.mark.parametrize("failure", ["read", "write", "cap", "endpoint", "encode", "cancel", "recover"])
def test_degraded_paths_and_ticket_cleanup(monkeypatch: pytest.MonkeyPatch, failure: str) -> None:
    class FailingCoder(JsonCoder):
        @classmethod
        def encode(cls, value: Any) -> bytes:
            raise RuntimeError("encode failed")

    async def verify() -> None:
        backend = InMemoryBackend(max_entries=4)
        app = FastAPI()
        config = CacheConfig(
            backend, scope_id="a", expire=60,
            coder=FailingCoder if failure == "encode" else JsonCoder,
            failure_policy=CacheFailurePolicy(recover_json=True, strict_read=True),
        )
        handle = CacheHandle(config)
        admitted, release = asyncio.Event(), asyncio.Event()

        @app.get("/value")
        @cache(scope="app", tags=["a"], key_builder=_constant)
        async def value() -> int:
            admitted.set()
            if failure == "endpoint":
                raise RuntimeError("endpoint failed")
            if failure == "cancel":
                await release.wait()
            return 1

        async def fail(*args: Any, **kwargs: Any) -> Any:
            raise RuntimeError("backend failed")

        await handle.start(app)
        if failure == "read":
            monkeypatch.setattr(backend, "_tag_lookup", fail)
        elif failure == "write":
            monkeypatch.setattr(backend, "_tag_store", fail)
        elif failure == "cap":
            monkeypatch.setattr(inmemory, "_MAX_TAG_TICKETS", 0)
        elif failure == "recover":
            key = _physical_key(config, "", "logical", ("a",))
            _, _, ticket = await backend._tag_lookup(key, ("a",))
            assert ticket is not None
            try:
                assert await backend._tag_store(ticket, b"invalid", 60)
            finally:
                backend._tag_release(ticket)

        async with _client(app) as client:
            if failure == "cancel":
                task = asyncio.create_task(client.get("/value"))
                await admitted.wait()
                closing = asyncio.create_task(handle.aclose())
                await asyncio.sleep(0)  # yield once to admit the drain waiter
                assert not closing.done()
                with pytest.raises(CacheScopeError):
                    await handle.invalidate_tags("a")
                task.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await task
                await closing
            elif failure in ("endpoint", "encode"):
                with pytest.raises(RuntimeError, match=failure):
                    await client.get("/value")
            else:
                result = await client.get("/value", headers={"If-None-Match": "*"})
                assert result.status_code == 200
                assert result.json() == 1
                assert "ETag" not in result.headers
                assert "no-store" in result.headers["Cache-Control"]
            assert not backend._tag_tickets
            if failure != "recover":
                assert not backend._store
        await handle.aclose()

    asyncio.run(verify())


def test_config_validation_and_loop_binding() -> None:
    backend = InMemoryBackend(max_entries=4)
    tickets: List[_TagTicket] = []

    async def first() -> None:
        app = FastAPI()
        handle = CacheHandle(CacheConfig(backend, scope_id="a", expire=30))
        await handle.start(app)
        for tags in ((), ("a", "a"), ("UP",)):
            with pytest.raises(ValueError, match="tag"):
                await handle.invalidate_tags(*tags)
        for namespace in (1, "\ud800"):
            with pytest.raises(CacheScopeError):
                await handle.invalidate_tags("a", namespace=namespace)  # type: ignore[arg-type]
        assert await handle.invalidate_tags("a") == 0
        _, _, ticket = await backend._tag_lookup("scope:ns:key", ("a",))
        assert ticket is not None
        backend._tag_release(ticket)
        tickets.append(ticket)
        await handle.aclose()
        with pytest.raises(CacheScopeError):
            await handle.invalidate_tags("a")

    asyncio.run(first())

    async def second() -> None:
        app = FastAPI()
        handle = CacheHandle(CacheConfig(backend, scope_id="a", expire=30))
        await handle.start(app)
        with pytest.raises(CacheScopeError, match="event loop"):
            await handle.invalidate_tags("a")
        with pytest.raises(_TagLoopError):
            await backend.get("key")
        with pytest.raises(_TagLoopError):
            await backend.set("key", b"value")
        with pytest.raises(_TagLoopError):
            await backend.clear()
        with pytest.raises(_TagLoopError):
            backend._tag_release(tickets[0])
        await handle.aclose()
        assert not backend._active_loops

        for invalid_backend, expire in ((InMemoryBackend(), 30), (InMemoryBackend(max_entries=4), None)):
            bad_app = FastAPI()
            bad = CacheHandle(CacheConfig(invalid_backend, scope_id="b", expire=expire, enable=False))

            @bad_app.get("/value")
            @cache(scope="app", tags=["a"])
            async def value() -> int:
                return 1

            await bad.start(bad_app)
            async with _client(bad_app) as client:
                with pytest.raises((CacheScopeError, ValueError)):
                    await client.get("/value")
            await bad.aclose()

    asyncio.run(second())


def test_binding_cannot_race_foreign_pending_operation() -> None:
    backend = InMemoryBackend(max_entries=4)
    entered, release = threading.Event(), threading.Event()

    async def foreign() -> None:
        async with backend._operation():
            entered.set()
            assert release.wait(5)

    thread = threading.Thread(target=lambda: asyncio.run(foreign()))
    thread.start()
    try:
        assert entered.wait(5)

        async def bind() -> None:
            with pytest.raises(_TagLoopError):
                backend._bind_tag_loop()

        asyncio.run(bind())
    finally:
        release.set()
        thread.join(5)
    assert not thread.is_alive()
    assert not backend._active_loops

    async def valid() -> None:
        backend._bind_tag_loop()
        async with backend._get_lock():
            started = asyncio.Event()

            async def waiting() -> None:
                started.set()
                await backend.get("key")

            tasks = [asyncio.create_task(waiting()) for _ in range(2)]
            await started.wait()
            await asyncio.sleep(0)
            for task in tasks:
                task.cancel()
            for task in tasks:
                with pytest.raises(asyncio.CancelledError):
                    await task
        assert not backend._active_loops

        _, _, ticket = await backend._tag_lookup("scope:ns:key", ("a",))
        assert ticket is not None
        backend._tag_release(ticket)

    asyncio.run(valid())


def test_redis_tag_configuration_is_rejected_without_io() -> None:
    pytest.importorskip("redis")
    from redis.asyncio import Redis

    from fastapi_cache.backends.redis import RedisBackend

    async def verify() -> None:
        redis = Redis.from_url("redis://127.0.0.1:1", decode_responses=False)
        app = FastAPI()
        handle = CacheHandle(CacheConfig(RedisBackend(redis), scope_id="a", expire=60))

        @app.get("/value")
        @cache(scope="app", tags=["a"])
        async def value() -> int:
            raise AssertionError("must not invoke")

        await handle.start(app)
        try:
            with pytest.raises(CacheScopeError, match="bounded InMemory"):
                await handle.invalidate_tags("a")
            async with _client(app) as client:
                with pytest.raises(CacheScopeError, match="bounded InMemory"):
                    await client.get("/value")
        finally:
            await handle.aclose()
            await redis.close()

    asyncio.run(verify())


def test_authenticated_custom_builder_and_private_http() -> None:
    async def verify() -> None:
        backend = InMemoryBackend(max_entries=10)
        app = FastAPI()
        handle = CacheHandle(CacheConfig(backend, scope_id="a", expire=60))

        def identity(*args: Any, **kwargs: Any) -> str:
            return kwargs["request"].headers.get("X-Identity", "")

        @app.get("/value")
        @cache(scope="app", tags=["a"], cache_authenticated=True, key_builder=identity)
        async def value(request: Request) -> str:
            return request.headers["X-Identity"]

        await handle.start(app)
        async with _client(app) as client:
            for identity_value in ("one", "two"):
                headers = {"X-Identity": identity_value, "Authorization": "Bearer dummy"}
                result = await client.get("/value", headers=headers)
                assert result.json() == identity_value
                assert result.headers["X-FastAPI-Cache"] == "MISS"
                assert result.headers["Cache-Control"] == "private, no-store"
                hit = await client.get("/value", headers=headers)
                assert hit.json() == identity_value
                assert hit.headers["X-FastAPI-Cache"] == "HIT"
                assert hit.headers["Cache-Control"] == "private, no-store"
            assert await handle.invalidate_tags("a") == 2
        assert not backend._tag_tickets
        await handle.aclose()

    asyncio.run(verify())
