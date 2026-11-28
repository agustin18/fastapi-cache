"""Integrated descriptive measurement; isolated wheels and disposable Redis DB12.

Per-operation client wall time includes qualification round trips. No
performance threshold or production latency certification.
"""

import argparse
import asyncio
import json
import statistics
import sys
import time
from importlib.metadata import PackageNotFoundError, distribution, version
from pathlib import Path
from typing import Any, Dict, List, Tuple
from unittest.mock import patch

import httpx
from fastapi import FastAPI
from redis.asyncio import Redis

import fastapi_cache
from fastapi_cache import CacheConfig, CacheHandle
from fastapi_cache.app import _physical_key
from fastapi_cache.backends.inmemory import InMemoryBackend
from fastapi_cache.backends.redis import RedisBackend
from fastapi_cache.decorator import cache

URL = "redis://127.0.0.1:6379/12"
ROOT = "__fastapi_cache_tags_v1__:"
MODES = ("published", "candidate-off", "candidate-opted-untagged", "candidate-on")


def require(ok: bool, message: str) -> None:
    if not ok:
        raise RuntimeError(message)


def describe(samples: List[int]) -> Dict[str, Any]:
    require(bool(samples) and all(x > 0 for x in samples), "Invalid timing samples")
    return {"count": len(samples), "median_ns": statistics.median(samples),
            "max_ns": max(samples), "samples_ns": samples}


def builder(*args: Any, **kwargs: Any) -> str:
    return "v1b:" + str(kwargs["kwargs"]["number"])


async def write(backend: Any, key: str, tags: Tuple[str, ...], expire: int, value: bytes = b"value") -> None:
    if tags:
        _, _, ticket = await backend._tag_lookup(key, tags, refresh=True)
        if ticket is None:
            raise RuntimeError("Missing admission")
        try:
            require(await backend._tag_store(ticket, value, expire), "Unexpected admission rejection")
        finally:
            if isinstance(backend, InMemoryBackend):
                backend._tag_release(ticket)
            else:
                await backend._tag_release(ticket)
    else:
        await backend.set(key, value, expire)


async def http_hit(backend: Any, tagged: bool, samples: int) -> Dict[str, Any]:
    app = FastAPI()
    handle = CacheHandle(CacheConfig(backend, scope_id="v1b-http", expire=600))
    options: Dict[str, Any] = {"scope": "app", "key_builder": builder}
    if tagged:
        options["tags"] = ("items",)
    calls = 0

    @app.get("/value")
    @cache(**options)
    async def value(number: int) -> int:
        nonlocal calls
        calls += 1
        return number

    await handle.start(app)
    try:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as http:
            first = await http.get("/value?number=1")
            require(first.status_code == 200 and first.json() == 1 and
                    first.headers["X-FastAPI-Cache"] == "MISS", "HTTP MISS")
            for _ in range(16):
                require((await http.get("/value?number=1")).headers["X-FastAPI-Cache"] == "HIT", "Warmup HIT")
            raw = []
            for _ in range(samples):
                start = time.perf_counter_ns()
                response = await http.get("/value?number=1")
                raw.append(time.perf_counter_ns() - start)
                require(response.status_code == 200 and response.json() == 1 and
                        response.headers["X-FastAPI-Cache"] == "HIT", "Measured HIT")
            require(calls == 1, "Endpoint unexpectedly reexecuted")
        require(await handle.clear() == 1, "HTTP scope cleanup")
        return describe(raw)
    finally:
        await handle.aclose()


async def local_churn(tagged: bool, capacity: int, expiry: bool) -> Dict[str, Any]:
    backend = InMemoryBackend(max_entries=capacity)
    config = CacheConfig(backend, scope_id="v1b-local")
    tags = ("a", "b") if tagged else ()
    now = 1000000
    raw: List[int] = []
    # Deterministic backend clock for eviction correctness, not a real
    # wall-clock expiration measurement. Timing uses perf_counter_ns.
    with patch.object(InMemoryBackend, "_now", property(lambda self: now)):
        for i in range(capacity * 3):
            if expiry and i and i % capacity == 0:
                now += 10
            key = _physical_key(config, "catalog", str(i), **({"tags": tags} if tags else {}))
            start = time.perf_counter_ns()
            await write(backend, key, tags, 10 if expiry else 600)
            raw.append(time.perf_counter_ns() - start)
            require(len(backend._store) <= capacity, "Local capacity exceeded")
        require(len(backend._store) == capacity, "Wrong local capacity")
        if tagged:
            require(len(backend._tags_by_key) == capacity, "Local tag cardinality")
            require(sum(map(len, backend._keys_by_tag.values())) == capacity * 2, "Local memberships")
            require(not backend._tag_tickets, "Local ticket leak")
        first = _physical_key(config, "catalog", "0", **({"tags": tags} if tags else {}))
        require(await backend.get(first) is None, "Old local value survived eviction")
        result = {"capacity": capacity, "clock": "simulated-expiry" if expiry else "fixed-lru",
                  "writes": describe(raw), "resident": len(backend._store)}
        app = FastAPI()
        handle = CacheHandle(config)
        await handle.start(app)
        try:
            count = await handle.invalidate_tags(*tags, namespace="catalog") if tagged else await handle.clear(namespace="catalog")
            require(count == capacity and not backend._store, "Local removal count")
            if tagged:
                require(not backend._tags_by_key and not backend._keys_by_tag, "Local metadata leak")
        finally:
            await handle.aclose()
        return result


async def counters(client: Any) -> Dict[str, int]:
    data = await client.hgetall(ROOT + "control")
    return {key: int(data.get(key.encode(), 0)) for key in ("entries", "members", "bytes", "tickets")}


async def redis_case(backend: Any, client: Any, size: int, tags: Tuple[str, ...]) -> Dict[str, Any]:
    config = CacheConfig(backend, scope_id="v1b-scale", expire=600)
    app = FastAPI()
    handle = CacheHandle(config)
    await handle.start(app)
    raw = []
    memory_before = int((await client.info("memory"))["used_memory"])
    try:
        for i in range(size):
            key = _physical_key(config, "catalog", str(i), **({"tags": tags} if tags else {}))
            start = time.perf_counter_ns()
            await write(backend, key, tags, 600)
            raw.append(time.perf_counter_ns() - start)
        before = await counters(client)
        if tags:
            require(before == {"entries": size, "members": size * len(tags), "bytes": size * 5, "tickets": 0},
                    "Redis count/bytes mismatch")
        memory_after = int((await client.info("memory"))["used_memory"])
        start = time.perf_counter_ns()
        removed = await handle.invalidate_tags(*tags, namespace="catalog") if tags else await handle.clear(namespace="catalog")
        remove_ns = time.perf_counter_ns() - start
        require(removed == size, "Redis removal count")
        require(await counters(client) == {"entries": 0, "members": 0, "bytes": 0, "tickets": 0},
                "Redis metadata leak")
        return {"size": size, "tag_count": len(tags), "writes": describe(raw),
                "removed": removed, "remove_ns": remove_ns,
                "operation": "OR-invalidate" if tags else "namespace-clear",
                "server_used_memory_before": memory_before, "server_used_memory_after": memory_after,
                "server_used_memory_delta": memory_after - memory_before, "metadata": before}
    finally:
        await handle.aclose()


async def redis_expiry_churn(backend: Any, client: Any, tags: Tuple[str, ...], batches: int) -> Dict[str, Any]:
    config = CacheConfig(backend, scope_id="v1b-expiry", expire=60)
    raw: List[int] = []
    waits: List[float] = []
    for batch in range(batches):
        keys = [_physical_key(config, "catalog", str(batch * 64 + i), **({"tags": tags} if tags else {})) for i in range(64)]
        for key in keys:
            start = time.perf_counter_ns()
            await write(backend, key, tags, 1)
            raw.append(time.perf_counter_ns() - start)
        # Barrier uses Redis expiry observation; no clock mutation.
        start_wait = time.monotonic()
        while await client.exists(*keys):
            require(time.monotonic() - start_wait < 10, "Redis expiry barrier timed out")
            await asyncio.sleep(0.025)
        waits.append(time.monotonic() - start_wait)
        if tags:
            c = await counters(client)
            require(c["entries"] <= 64 and c["tickets"] == 0, "Expired debt grew beyond batch")
    app = FastAPI()
    handle = CacheHandle(config)
    await handle.start(app)
    try:
        count = await handle.invalidate_tags(*tags, namespace="catalog") if tags else await handle.clear(namespace="catalog")
        require(count == 0, "Expired entries counted live")
        require(await counters(client) == {"entries": 0, "members": 0, "bytes": 0, "tickets": 0}, "Expired debt remains")
    finally:
        await handle.aclose()
    return {"writes": describe(raw), "batches": batches, "batch_size": 64,
            "expiry_wait_seconds": waits, "live_removed": count}


async def run(mode: str, samples: int, batches: int) -> Dict[str, Any]:
    tagged = mode == "candidate-on"
    opted = tagged or mode == "candidate-opted-untagged"
    client = Redis.from_url(URL, socket_timeout=10)
    try:
        require(not await client.dbsize(), "Expected fresh dedicated Redis DB12")
        options = {"enable_tags": True} if opted else {}
        backend = RedisBackend(client, **options)
        rows = []
        http = await http_hit(backend, tagged, samples)
        for size in (10, 100, 1000, 4096):
            for cardinality in ((1, 8) if tagged else (0,)):
                tags = tuple("tag-" + str(i) for i in range(cardinality))
                rows.append(await redis_case(backend, client, size, tags))
        expiry = await redis_expiry_churn(backend, client, ("a", "b") if tagged else (), batches)
        remaining = [key async for key in client.scan_iter()]
        require(all(key.startswith(ROOT.encode()) for key in remaining), "Unexpected residual Redis keys")
        if remaining:
            require(opted and len(remaining) == 7, "Unexpected residual metadata")
            require(await client.delete(*remaining) == 7, "Offline benchmark cleanup")
        require(not await client.dbsize(), "Benchmark leaked Redis keys")
    finally:
        await client.aclose()
    local = []
    if mode != "candidate-opted-untagged":
        for size in (100, 1000):
            for expires in (False, True):
                local.append(await local_churn(tagged, size, expires))
    return {"mode": mode, "version": version("fastapi-cache-stable"),
            "redis_http": http, "redis_scaling": rows, "redis_expiry": expiry, "local_churn": local}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=MODES, required=True)
    parser.add_argument("--samples", type=int, required=True)
    parser.add_argument("--batches", type=int, required=True)
    parser.add_argument("--expected-version", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    location = Path(fastapi_cache.__file__).resolve()  # type: ignore[arg-type]
    require("site-packages" in location.parts and Path(sys.prefix) in location.parents, "Not installed")
    require(version("fastapi-cache-stable") == args.expected_version, "Wrong version")
    require(hasattr(CacheHandle, "invalidate_tags") == (args.mode != "published"), "Wrong runtime")
    try:
        distribution("fastapi-cache2")
    except PackageNotFoundError:
        pass
    else:
        raise RuntimeError("Conflicting import owner")
    require(args.samples >= 128 and args.batches >= 2, "Insufficient samples")
    result = asyncio.run(run(args.mode, args.samples, args.batches))
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"mode": args.mode, "http_count": result["redis_http"]["count"],
                      "redis_cases": len(result["redis_scaling"]), "local_cases": len(result["local_churn"])}))


if __name__ == "__main__":
    main()
