"""Separate installed-version rollback probe. Only disposable loopback DBs."""

import argparse
import asyncio
import json
import sys
from importlib.metadata import PackageNotFoundError, distribution, version
from pathlib import Path
from typing import Any, Dict, List
from urllib.parse import urlsplit

import httpx
from fastapi import FastAPI
from redis.asyncio import Redis

import fastapi_cache
from fastapi_cache import CacheConfig, CacheHandle
from fastapi_cache.app import _physical_key
from fastapi_cache.backends.redis import RedisBackend
from fastapi_cache.decorator import cache

OLD = "redis://127.0.0.1:6379/13"
NEW = "redis://127.0.0.1:6379/14"
ROOT = "__fastapi_cache_tags_v1__:"
SCOPE = "__fastapi_cache_app_v1__:v1b-rollback:"
GUARD = "v1b-rollback:unrelated"


def require(ok: bool, message: str) -> None:
    if not ok:
        raise RuntimeError(message)


def verify_install(expected: str, candidate: bool) -> None:
    location = Path(fastapi_cache.__file__).resolve()  # type: ignore[arg-type]
    require("site-packages" in location.parts and Path(sys.prefix) in location.parents,
            "Expected installed distribution outside checkout")
    require(version("fastapi-cache-stable") == expected, "Wrong distribution version")
    # Candidate still has 0.8.0 metadata before staging. Check feature
    # identity as well as the externally verified wheel hash.
    require(hasattr(CacheHandle, "invalidate_tags") == candidate, "Wrong installed runtime")
    try:
        distribution("fastapi-cache2")
    except PackageNotFoundError:
        pass
    else:
        raise RuntimeError("Conflicting import owner")


def builder(*args: Any, **kwargs: Any) -> str:
    return "v1b-rollback-key"


async def keys(client: Any, pattern: str) -> List[bytes]:
    return [key async for key in client.scan_iter(match=pattern)]


async def run(stage: str) -> Dict[str, Any]:
    # Fixed DBs intentionally disallow a caller-provided production URL.
    for url in (OLD, NEW):
        require(urlsplit(url).hostname == "127.0.0.1", "Not loopback")
    old = Redis.from_url(OLD, socket_timeout=5)
    new = Redis.from_url(NEW, socket_timeout=5)
    client = new if stage.startswith("candidate") else old
    candidate = stage.startswith("candidate")
    options: Dict[str, Any] = {"enable_tags": True} if candidate else {}
    backend = RedisBackend(client, **options)
    app = FastAPI()
    config = CacheConfig(backend, scope_id="v1b-rollback", expire=3600)
    handle = CacheHandle(config)
    plain_key = _physical_key(config, "orders", "v1b-rollback-key")
    plain_bytes = plain_key.encode("ascii")
    calls = 0

    @app.get("/value")
    @cache(scope="app", namespace="orders", key_builder=builder)
    async def value() -> dict:
        nonlocal calls
        calls += 1
        return {"revision": stage}

    tagged_options: Dict[str, Any] = {"scope": "app", "namespace": "orders", "key_builder": builder}
    if candidate:
        tagged_options["tags"] = ("orders",)

    @app.get("/tagged")
    @cache(**tagged_options)
    async def tagged() -> dict:
        nonlocal calls
        calls += 1
        return {"revision": "tagged"}

    try:
        if stage == "published-seed":
            require(not await old.dbsize() and not await new.dbsize(), "Expected fresh disposable DBs")
            await old.set(GUARD, b"retain")
        elif stage == "candidate-seed":
            require(not await new.dbsize(), "Candidate database must be fresh")
            require(await old.get(GUARD) == b"retain", "Published DB changed")
            require(await keys(old, SCOPE + "*") == [plain_bytes], "Published key bytes changed")
            require(json.loads(await old.get(plain_key)) == {"revision": "published-seed"}, "Published value changed")
            await new.set(GUARD, b"retain")
        elif stage == "published-rollback":
            # Old version is never allowed to mutate candidate storage.
            # Explicitly clear the old namespace after draining candidate
            # writers, so old values cannot reappear following migration.
            require(len(await keys(new, ROOT + "*")) == 7, "Expected drained candidate metadata")
            require(len(await keys(new, SCOPE + "*")) == 2, "Expected candidate entries")
            require(plain_bytes in await keys(new, SCOPE + "*"), "Candidate changed ordinary app key")
            require(json.loads(await new.get(plain_key)) == {"revision": "candidate-seed"}, "Candidate ordinary value changed")
            require(await keys(old, SCOPE + "*") == [plain_bytes], "Old key changed")
            require(json.loads(await old.get(plain_key)) == {"revision": "published-seed"}, "Old value unexpectedly changed")
            require(await handle_clear_after_start(handle, app) == 1, "Old namespace not cleared")
        else:
            raise RuntimeError("Unknown rollback stage")

        if stage != "published-rollback":
            await handle.start(app)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as http:
            first = await http.get("/value")
            require(first.status_code == 200 and first.json() == {"revision": stage}, "Unexpected value")
            require(first.headers["X-FastAPI-Cache"] == "MISS", "Expected MISS")
            hit = await http.get("/value")
            require(hit.json() == first.json() and hit.headers["X-FastAPI-Cache"] == "HIT", "Expected HIT")
            if candidate:
                tag = await http.get("/tagged")
                require(tag.json() == {"revision": "tagged"} and tag.headers["X-FastAPI-Cache"] == "MISS", "Tag isolation")
                require(await handle.invalidate_tags("orders", namespace="orders") == 1, "Invalidation count")
                require((await http.get("/value")).headers["X-FastAPI-Cache"] == "HIT", "Untagged value removed")
                require((await http.get("/tagged")).headers["X-FastAPI-Cache"] == "MISS", "Tagged value resurrected")
        await handle.aclose()
        require(await client.get(GUARD) == b"retain", "Unrelated value deleted")
        require(plain_bytes in await keys(client, SCOPE + "*"), "Ordinary key identity changed")
        require(json.loads(await client.get(plain_key)) == {"revision": stage}, "Ordinary raw bytes not compatible")
        if candidate:
            require(await new.hget(ROOT + "control", "tickets") == b"0", "Undrained tickets")
        if stage == "published-rollback":
            # Remove ONLY the drained candidate namespace and fixed
            # metadata family offline. Never FLUSHDB or mix writers.
            candidate_keys = await keys(new, SCOPE + "*")
            family = await keys(new, ROOT + "*")
            require(len(candidate_keys) == 2 and len(family) == 7, "Unexpected cleanup boundary")
            require(await new.delete(*candidate_keys, *family) == 9, "Offline cleanup count")
            require(await new.get(GUARD) == b"retain" and await new.dbsize() == 1,
                    "Rollback cleanup touched foreign data")
        result = {"stage": stage, "calls": calls, "old_dbsize": await old.dbsize(),
                  "new_dbsize": await new.dbsize(), "version": version("fastapi-cache-stable"),
                  "ordinary_physical_key": plain_key}
        if stage == "published-rollback":
            old_keys = await keys(old, SCOPE + "*")
            require(len(old_keys) == 1, "Unexpected old rollback key count")
            require(await old.delete(*old_keys, GUARD) == 2, "Old probe cleanup failed")
            require(await new.delete(GUARD) == 1, "New probe cleanup failed")
            require(not await old.dbsize() and not await new.dbsize(), "Probe leaked keys")
        return result
    finally:
        await old.aclose()
        await new.aclose()


async def handle_clear_after_start(handle: CacheHandle, app: FastAPI) -> int:
    await handle.start(app)
    return await handle.clear(namespace="orders")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--stage", choices=["published-seed", "candidate-seed", "published-rollback"], required=True)
    parser.add_argument("--expected-version", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    verify_install(args.expected_version, args.stage.startswith("candidate"))
    result = asyncio.run(run(args.stage))
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result))


if __name__ == "__main__":
    main()
