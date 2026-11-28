"""T1a local index/fence primitives; public decorator integration is separate."""

import asyncio
from typing import Tuple

import pytest

from fastapi_cache.backends import inmemory
from fastapi_cache.backends.inmemory import InMemoryBackend, _TagTicket

SCOPE = "__fastapi_cache_app_v1__:a"
OTHER = "__fastapi_cache_app_v1__:b"
NS = SCOPE + ":catalog"
NS2 = SCOPE + ":other"
KEY = NS + ":key"
TAGS = ("products", "stock")


async def admit(
    backend: InMemoryBackend, key: str = KEY, tags: Tuple[str, ...] = TAGS,
    refresh: bool = False,
) -> _TagTicket:
    ttl, value, ticket = await backend._tag_lookup(key, tags, refresh=refresh)
    assert (ttl, value) == (0, None)
    assert ticket is not None
    return ticket


async def write(
    backend: InMemoryBackend, key: str = KEY, tags: Tuple[str, ...] = TAGS,
    expire: int = 30,
) -> None:
    ticket = await admit(backend, key, tags, refresh=True)
    try:
        assert await backend._tag_store(ticket, b"value", expire)
    finally:
        backend._tag_release(ticket)


def test_union_live_counts_and_scope_isolation(monkeypatch: pytest.MonkeyPatch) -> None:
    now = [100]
    monkeypatch.setattr(inmemory.time, "time", lambda: now[0])

    async def verify() -> None:
        backend = InMemoryBackend(max_entries=10)
        await write(backend)
        await write(backend, NS + ":other", ("products",), expire=1)
        await write(backend, NS2 + ":key")
        await write(backend, OTHER + ":catalog:key")
        assert await backend._tag_lookup(KEY, TAGS) == (30, b"value", None)
        now[0] = 101
        assert await backend._tag_invalidate(SCOPE, NS, TAGS) == 1
        assert await backend._tag_invalidate(SCOPE, NS, TAGS) == 0
        assert await backend.get(KEY) is None
        assert await backend.get(NS + ":other") is None
        assert await backend.get(NS2 + ":key") == b"value"
        assert await backend.get(OTHER + ":catalog:key") == b"value"
        assert len(backend._tags_by_key) == 2
        assert len(backend._keys_by_tag) == 4
        assert await backend.clear(namespace=SCOPE) == 1
        assert await backend.clear(namespace=OTHER) == 1
        assert not backend._keys_by_tag
        assert not backend._tags_by_key

    asyncio.run(verify())


def test_expiry_lru_raw_overwrite_and_membership(monkeypatch: pytest.MonkeyPatch) -> None:
    now = [100]
    monkeypatch.setattr(inmemory.time, "time", lambda: now[0])

    async def verify() -> None:
        backend = InMemoryBackend(max_entries=2)
        await write(backend, expire=1)
        now[0] += 1
        ticket = await admit(backend)
        backend._tag_release(ticket)
        assert not backend._keys_by_tag
        await write(backend)
        await backend.set(KEY, b"raw", expire=30)
        assert not backend._tags_by_key
        ticket = await admit(backend)
        backend._tag_release(ticket)
        assert await backend.get(KEY) == b"raw"
        await write(backend)
        await write(backend, NS + ":second", ("other",))
        await backend.set("ordinary", b"ordinary")
        assert KEY not in backend._tags_by_key
        assert (NS, "products") not in backend._keys_by_tag
        assert await backend.clear(key=NS + ":second") == 1
        assert not backend._keys_by_tag

    asyncio.run(verify())


def test_fence_empty_invalidation_clear_and_new_admission(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(inmemory.time, "time", lambda: 100)

    async def verify() -> None:
        backend = InMemoryBackend(max_entries=10)
        stale = await admit(backend)
        sibling = await admit(backend, NS2 + ":key")
        foreign = await admit(backend, OTHER + ":catalog:key")
        assert await backend._tag_invalidate(SCOPE, NS, TAGS) == 0
        assert not await backend._tag_store(stale, b"stale", 30)
        assert not await backend._tag_store(sibling, b"stale", 30)
        assert await backend._tag_store(foreign, b"foreign", 30)
        fresh = await admit(backend)
        assert await backend._tag_store(fresh, b"fresh", 30)
        for ticket in (stale, sibling, foreign, fresh):
            backend._tag_release(ticket)
        assert not backend._tag_tickets
        assert not await backend._tag_store(stale, b"stale", 30)
        assert await backend._tag_lookup(KEY, TAGS) == (30, b"fresh", None)

        for namespace, key in ((NS, None), (SCOPE, None), (None, KEY), ("__fastapi_cache_app_v1__", None)):
            pending = await admit(backend, refresh=True)
            await backend.clear(namespace=namespace, key=key)
            assert not await backend._tag_store(pending, b"stale", 30)
            backend._tag_release(pending)
        pending = await admit(backend)
        foreign_pending = await admit(backend, OTHER + ":catalog:key")
        await backend.clear()
        await backend.clear(namespace=OTHER)
        assert not await backend._tag_store(pending, b"stale", 30)
        assert not await backend._tag_store(foreign_pending, b"stale", 30)
        backend._tag_release(pending)
        backend._tag_release(foreign_pending)
        fresh = await admit(backend, refresh=True)
        assert await backend._tag_store(fresh, b"fresh", 30)
        backend._tag_release(fresh)

    asyncio.run(verify())


def test_bounds_bypass_without_eviction(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(inmemory, "_MAX_TAGGED_ENTRIES", 1)
    monkeypatch.setattr(inmemory, "_MAX_TAG_TICKETS", 1)

    async def verify() -> None:
        backend = InMemoryBackend(max_entries=3)
        await backend.set("ordinary", b"keep")
        await write(backend)
        ticket = await admit(backend, NS + ":second")
        assert await backend._tag_lookup(NS + ":third", TAGS) == (0, None, None)
        assert not await backend._tag_store(ticket, b"no room", 30)
        assert await backend.get("ordinary") == b"keep"
        assert await backend.get(KEY) == b"value"
        backend._tag_release(ticket)
        assert not backend._tag_tickets
        with pytest.raises(ValueError, match="bounded"):
            await InMemoryBackend()._tag_lookup(KEY, TAGS)
        ticket = await admit(backend, refresh=True)
        with pytest.raises(ValueError, match="positive"):
            await backend._tag_store(ticket, b"invalid", 0)
        backend._tag_release(ticket)
        await write(backend)  # replacement at metadata cap is allowed

    asyncio.run(verify())


def test_registration_failure_removes_partial_membership(monkeypatch: pytest.MonkeyPatch) -> None:
    async def verify() -> None:
        backend = InMemoryBackend(max_entries=10)
        ticket = await admit(backend)

        def fail(key: str, tags: Tuple[str, ...]) -> None:
            backend._tags_by_key[key] = tags
            backend._keys_by_tag[(NS, tags[0])] = {key}
            raise RuntimeError("synthetic failure")

        monkeypatch.setattr(backend, "_register_tags", fail)
        try:
            with pytest.raises(RuntimeError, match="synthetic"):
                await backend._tag_store(ticket, b"value", 30)
        finally:
            backend._tag_release(ticket)
        assert await backend.get(KEY) is None
        assert not backend._tags_by_key
        assert not backend._keys_by_tag
        assert not backend._tag_tickets

    asyncio.run(verify())


def test_cancel_waiting_lookup_and_admitted_writer_cleanup() -> None:
    async def verify() -> None:
        backend = InMemoryBackend(max_entries=10)
        async with backend._get_lock():
            started = asyncio.Event()

            async def blocked() -> None:
                started.set()
                await backend._tag_lookup(KEY, TAGS)

            task = asyncio.create_task(blocked())
            await started.wait()
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
        assert not backend._tag_tickets

        admitted = asyncio.Event()
        hold = asyncio.Event()

        async def writer() -> None:
            ticket = await admit(backend)
            try:
                admitted.set()
                await hold.wait()
            finally:
                backend._tag_release(ticket)

        task = asyncio.create_task(writer())
        await admitted.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert not backend._tag_tickets
        assert await backend.get(KEY) is None

    asyncio.run(verify())


def test_repeated_churn_has_no_ticket_or_index_history() -> None:
    async def verify() -> None:
        backend = InMemoryBackend(max_entries=4)
        for i in range(100):
            key = NS + ":" + str(i)
            tags = ("tag-" + str(i),)
            await write(backend, key, tags)
            assert len(backend._tags_by_key) <= 4
            assert len(backend._keys_by_tag) <= 4
            assert not backend._tag_tickets
        assert await backend.clear(namespace=SCOPE) == 4
        assert not backend._tags_by_key
        assert not backend._keys_by_tag

    asyncio.run(verify())


def test_private_boundary_and_membership_cap() -> None:
    async def verify() -> None:
        backend = InMemoryBackend(max_entries=2)
        tags = tuple("tag-" + str(i) for i in range(8))
        await write(backend, tags=tags)
        assert len(backend._keys_by_tag) == 8
        for invalid in ((), tags + ("ninth",)):
            with pytest.raises(ValueError, match="tag count"):
                await backend._tag_lookup(KEY, invalid)
            with pytest.raises(ValueError, match="boundary"):
                await backend._tag_invalidate(SCOPE, NS, invalid)
        with pytest.raises(ValueError, match="boundary"):
            await backend._tag_invalidate(OTHER, NS, tags)
        assert await backend.get(KEY) == b"value"
        assert await backend._tag_invalidate(SCOPE, NS, tags) == 1
        assert not backend._keys_by_tag

    asyncio.run(verify())


def test_concurrent_admissions_and_expired_eviction(monkeypatch: pytest.MonkeyPatch) -> None:
    now = [100]
    monkeypatch.setattr(inmemory.time, "time", lambda: now[0])

    async def verify() -> None:
        backend = InMemoryBackend(max_entries=2)
        first, second = await asyncio.gather(admit(backend), admit(backend))
        try:
            assert await backend._tag_store(first, b"first", 1)
            assert await backend._tag_store(second, b"second", 1)
        finally:
            backend._tag_release(first)
            backend._tag_release(second)
        assert await backend._tag_lookup(KEY, TAGS) == (1, b"second", None)
        await backend.set("ordinary", b"keep")
        now[0] += 1
        await backend.set("another", b"new")
        assert await backend.get("ordinary") == b"keep"
        assert not backend._tags_by_key
        assert not backend._keys_by_tag
        assert not backend._tag_tickets

    asyncio.run(verify())


def test_tag_capacity_uses_only_normal_victim(monkeypatch: pytest.MonkeyPatch) -> None:
    now = [100]
    monkeypatch.setattr(inmemory.time, "time", lambda: now[0])
    monkeypatch.setattr(inmemory, "_MAX_TAGGED_ENTRIES", 1)

    async def verify() -> None:
        backend = InMemoryBackend(max_entries=2)
        await backend.set("ordinary", b"keep")
        await write(backend, expire=1)
        # The ordinary LRU victim cannot free a metadata slot.
        ticket = await admit(backend, NS + ":second")
        try:
            assert not await backend._tag_store(ticket, b"new", 30)
            assert list(backend._recency or ()) == ["ordinary", KEY]
            assert set(backend._store) == {"ordinary", KEY}
        finally:
            backend._tag_release(ticket)

        # Once the tagged entry expires, ordinary expiry-first eviction
        # can free both the value slot and the metadata slot.
        now[0] += 1
        await write(backend, NS + ":second")
        assert await backend.get("ordinary") == b"keep"
        assert KEY not in backend._store
        assert set(backend._tags_by_key) == {NS + ":second"}
        assert len(backend._keys_by_tag) == 2

        # An existing raw key is not a new capacity insertion; it cannot
        # evict an unrelated indexed entry just to acquire membership.
        # Use a reserved-format raw key to keep the private API contract.
        await backend.clear(key="ordinary")
        raw_key = NS + ":raw"
        await backend.set(raw_key, b"keep")
        ticket = await admit(backend, raw_key)
        try:
            assert not await backend._tag_store(ticket, b"new", 30)
            assert await backend.get(raw_key) == b"keep"
        finally:
            backend._tag_release(ticket)

    asyncio.run(verify())


def test_tag_lookup_deadline_between_clock_samples(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(inmemory.time, "time", lambda: 100)

    async def verify() -> None:
        backend = InMemoryBackend(max_entries=2)
        await write(backend, expire=1)
        ticks = iter((100, 101))
        monkeypatch.setattr(InMemoryBackend, "_now", property(lambda self: next(ticks)))
        ticket = await admit(backend)
        backend._tag_release(ticket)
        assert not backend._store
        assert not backend._tags_by_key
        assert not backend._keys_by_tag

    asyncio.run(verify())
