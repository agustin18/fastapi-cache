"""Installed local migration/rollback evidence; no remote service required."""

import asyncio
from typing import Any

import httpx
from fastapi import FastAPI

from fastapi_cache import CacheConfig, CacheHandle
from fastapi_cache.app import _physical_key
from fastapi_cache.backends.inmemory import InMemoryBackend
from fastapi_cache.decorator import cache


def _builder(*args: Any, **kwargs: Any) -> str:
    return "raw"


def test_toggle_and_rollback_clear_preserve_legacy_identity() -> None:
    async def verify() -> None:
        backend = InMemoryBackend(max_entries=10)
        app = FastAPI()
        config = CacheConfig(backend, scope_id="shop-a", expire=60)
        handle = CacheHandle(config)
        calls = {"plain": 0, "tagged": 0, "other": 0}
        golden = (
            "__fastapi_cache_app_v1__:shop-a:"
            "1c168adb00d208e42f93314529f1fa9c0427eb63233ceda95a5db52b7012a719:"
            "d7439bee24773bcbfa2d0a97947ee36227b10d1022b1a55847e928965bb6bfde"
        )

        @app.get("/plain")
        @cache(scope="app", namespace="orders", key_builder=_builder)
        async def plain() -> int:
            calls["plain"] += 1
            return calls["plain"]

        @app.get("/empty")
        @cache(scope="app", namespace="orders", key_builder=_builder, tags=())
        async def empty() -> int:
            raise AssertionError("empty tags must reuse untagged entry")

        @app.get("/tagged")
        @cache(scope="app", namespace="orders", key_builder=_builder, tags=("orders",))
        async def tagged() -> int:
            calls["tagged"] += 1
            return 100 + calls["tagged"]

        @app.get("/other")
        @cache(scope="app", namespace="other", key_builder=_builder, tags=("orders",))
        async def other() -> int:
            calls["other"] += 1
            return calls["other"]

        await handle.start(app)
        assert _physical_key(config, "orders", "raw") == golden
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://app.test") as client:
            assert (await client.get("/plain")).json() == 1
            assert (await client.get("/empty")).json() == 1
            assert await backend.get(golden) == b"1"
            assert (await client.get("/tagged")).json() == 101
            assert (await client.get("/other")).json() == 1
            assert await handle.invalidate_tags("orders", namespace="orders") == 1
            assert (await client.get("/plain")).json() == 1
            assert (await client.get("/tagged")).json() == 102
            # Drain writers before deployment/rollback. A clear of the
            # old namespace removes both key spaces, not sibling data.
            assert not backend._tag_tickets
            assert await handle.clear(namespace="orders") == 2
            assert await backend.get(golden) is None
            assert (await client.get("/other")).json() == 1
            assert (await client.get("/plain")).json() == 2
            assert (await client.get("/empty")).json() == 2
            assert await backend.get(golden) == b"2"
        await handle.aclose()
        assert not backend._tag_tickets

    asyncio.run(verify())
