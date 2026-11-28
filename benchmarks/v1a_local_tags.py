"""V1a descriptive local smoke; run from an isolated installed wheel.

ASGI request latency and backend primitive scaling are different workloads.
No pass/fail timing budget; assertions check correctness, not speed.
"""

import argparse
import asyncio
import gc
import json
import statistics
import time
import tracemalloc
from importlib.metadata import version
from pathlib import Path
from typing import Any, Dict, List

import httpx
from fastapi import FastAPI

import fastapi_cache
from fastapi_cache import CacheConfig, CacheHandle
from fastapi_cache.app import _physical_key
from fastapi_cache.backends.inmemory import InMemoryBackend
from fastapi_cache.decorator import cache


def _builder(*args: Any, **kwargs: Any) -> str:
    return "v1a:" + str(kwargs["kwargs"]["number"])


async def http_samples(mode: str, samples: int) -> Dict[str, Any]:
    backend = InMemoryBackend(max_entries=64)
    app = FastAPI()
    handle = CacheHandle(CacheConfig(backend, scope_id="v1a", expire=120))
    options: Dict[str, Any] = {"scope": "app", "key_builder": _builder}
    if mode == "candidate-on":
        options["tags"] = ("products",)
    calls = 0

    @app.get("/value")
    @cache(**options)
    async def value(number: int) -> int:
        nonlocal calls
        calls += 1
        return number

    await handle.start(app)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://app.test") as client:
        first = await client.get("/value?number=1")
        assert first.status_code == 200 and first.json() == 1
        assert first.headers["X-FastAPI-Cache"] == "MISS"
        for _ in range(16):
            assert (await client.get("/value?number=1")).headers["X-FastAPI-Cache"] == "HIT"
        raw: List[int] = []
        for _ in range(samples):
            start = time.perf_counter_ns()
            response = await client.get("/value?number=1")
            raw.append(time.perf_counter_ns() - start)
            assert response.status_code == 200 and response.json() == 1
            assert response.headers["X-FastAPI-Cache"] == "HIT"
        assert calls == 1
    await handle.aclose()
    return {"samples_ns": raw, "median_ns": statistics.median(raw), "count": samples}


async def scaling(mode: str, size: int, cardinality: int, memory: bool) -> Dict[str, Any]:
    # Same fixed capacity, distinct keys, same encoded value size. In on
    # mode use the private T1 storage primitives and public invalidation;
    # off modes use ordinary set and namespace clear (different operation).
    backend = InMemoryBackend(max_entries=size)
    config = CacheConfig(backend, scope_id="v1a", expire=600)
    app = FastAPI()
    handle = CacheHandle(config)
    await handle.start(app)
    tags = tuple("tag-" + str(i) for i in range(cardinality))
    tagged = mode == "candidate-on"
    gc.collect()
    if memory:
        tracemalloc.start()
    try:
        start = time.perf_counter_ns()
        for i in range(size):
            logical = "item-" + str(i)
            if tagged:
                key = _physical_key(config, "catalog", logical, tags)
                _, _, ticket = await backend._tag_lookup(key, tags)
                assert ticket is not None
                try:
                    assert await backend._tag_store(ticket, b"value", 600)
                finally:
                    backend._tag_release(ticket)
            else:
                key = _physical_key(config, "catalog", logical)
                await backend.set(key, b"value", 600)
        fill_ns = time.perf_counter_ns() - start
        count = len(backend._store)
        assert count == size
        live_bytes, peak_bytes = tracemalloc.get_traced_memory() if memory else (None, None)
        indexed = len(backend._tags_by_key) if tagged else 0
        memberships = sum(map(len, backend._keys_by_tag.values())) if tagged else 0
        if tagged:
            assert indexed == size and memberships == size * cardinality
            assert not backend._tag_tickets
        start = time.perf_counter_ns()
        removed = await handle.invalidate_tags(*tags, namespace="catalog") if tagged else await handle.clear(namespace="catalog")
        remove_ns = time.perf_counter_ns() - start
        assert removed == size and not backend._store
        if tagged:
            assert not backend._tags_by_key and not backend._keys_by_tag
        await handle.aclose()
        return {
            "entries": size, "tags_per_entry": cardinality if tagged else 0,
            "indexed_entries": indexed, "memberships": memberships,
            "removed": removed, "operation": "invalidate_tags" if tagged else "namespace_clear",
            "fill_ns": None if memory else fill_ns,
            "remove_ns": None if memory else remove_ns,
            "traced_live_bytes": live_bytes, "traced_peak_bytes": peak_bytes,
        }
    finally:
        if memory:
            tracemalloc.stop()


async def run(mode: str, samples: int) -> Dict[str, Any]:
    rows = []
    for size in (10, 100, 1000, 10000):
        for cardinality in ((1, 8) if mode == "candidate-on" else (0,)):
            latency = await scaling(mode, size, cardinality, False)
            memory = await scaling(mode, size, cardinality, True)
            latency.update({key: memory[key] for key in ("traced_live_bytes", "traced_peak_bytes")})
            rows.append(latency)
    return {"mode": mode, "version": version("fastapi-cache-stable"), "http_hit": await http_samples(mode, samples), "scaling": rows}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=("published", "candidate-off", "candidate-on"), required=True)
    parser.add_argument("--samples", type=int, required=True)
    parser.add_argument("--expected-version", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    assert "site-packages" in str(Path(fastapi_cache.__file__).resolve())  # type: ignore[arg-type]
    assert version("fastapi-cache-stable") == args.expected_version
    result = asyncio.run(run(args.mode, args.samples))
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"mode": result["mode"], "version": result["version"], "http_count": result["http_hit"]["count"], "scaling_cases": len(result["scaling"])}))


if __name__ == "__main__":
    main()
