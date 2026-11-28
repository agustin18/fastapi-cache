"""Observe the actual maximum Redis tag idle horizon, without clock mutation."""

import argparse
import asyncio
import json
import sys
import time
from pathlib import Path
from typing import Any, Dict, List

from redis.asyncio import Redis

import fastapi_cache
from fastapi_cache import CacheConfig
from fastapi_cache.app import _physical_key
from fastapi_cache.backends._redis_tag_scripts import KEYS
from fastapi_cache.backends.redis import RedisBackend


def require(ok: bool, message: str) -> None:
    if not ok:
        raise RuntimeError(message)


async def clock(client: Any) -> int:
    seconds, micros = await client.time()
    return int(seconds) * 1000 + int(micros) // 1000


async def observe(output: Path) -> None:
    client = Redis.from_url("redis://127.0.0.1:6379/15", socket_timeout=5)
    backend = RedisBackend(client, enable_tags=True)
    config = CacheConfig(backend, scope_id="v1b-idle", expire=3600)
    key = _physical_key(config, "catalog", "idle", ("idle",))
    try:
        require(not await client.dbsize(), "Expected fresh disposable DB15")
        _, _, ticket = await backend._tag_lookup(key, ("idle",))
        if ticket is None:
            raise RuntimeError("Missing admission")
        require(await backend._tag_store(ticket, b"value", 3600), "Store failed")
        await backend._tag_release(ticket)
        _, _, stale = await backend._tag_lookup(key, ("idle",), refresh=True)
        if stale is None:
            raise RuntimeError("Missing stale ticket")
        # No release of stale ticket: idle expiry must reclaim it too.
        payload_deadline = await client.pexpiretime(key)
        deadlines = [await client.pexpiretime(k) for k in KEYS]
        start = await clock(client)
        require(len(set(deadlines)) == 1 and deadlines[0] == payload_deadline + 120000,
                "Unexpected common deadline")
        require(3590000 <= payload_deadline - start <= 3600000, "Wrong maximum TTL")
        start_monotonic = time.monotonic()
        samples: List[Dict[str, Any]] = []
        # Only observational commands, never lookup/clear/expiry mutation.
        for target in (payload_deadline, deadlines[0]):
            while True:
                now = await clock(client)
                sample = {"server_ms": now, "payload_exists": await client.exists(key),
                          "family_count": await client.exists(*KEYS)}
                samples.append(sample)
                output.write_text(json.dumps({"payload_deadline": payload_deadline,
                    "metadata_deadline": deadlines[0], "start_ms": start,
                    "samples": samples}, indent=2) + "\n", encoding="utf-8")
                print(json.dumps(sample), flush=True)
                if now >= target:
                    break
                await asyncio.sleep(min(30, max(0.01, (target - now) / 1000)))
            if target == payload_deadline:
                require(not await client.exists(key), "Payload survived deadline")
                require(await client.exists(*KEYS) == 7, "Family disappeared before grace")
            else:
                require(not await client.exists(*KEYS), "Family survived deadline")
        elapsed = time.monotonic() - start_monotonic
        require(elapsed >= 3700, "Idle horizon not observed in real elapsed time")
        _, _, fresh = await backend._tag_lookup(key, ("idle",))
        if fresh is None:
            raise RuntimeError("Missing fresh ticket")
        require(fresh.incarnation != stale.incarnation, "Reused incarnation")
        require(not await backend._tag_store(stale, b"stale", 60), "Expired ticket resurrected")
        require(await backend._tag_store(fresh, b"fresh", 60), "Fresh registration failed")
        require(await backend.get(key) == b"fresh", "Wrong fresh payload")
        result = {"payload_deadline": payload_deadline, "metadata_deadline": deadlines[0],
                  "start_ms": start, "elapsed_monotonic_seconds": elapsed, "samples": samples,
                  "fresh_incarnation": True, "stale_store_rejected": True}
        output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    finally:
        await client.aclose()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    location = Path(fastapi_cache.__file__).resolve()  # type: ignore[arg-type]
    require("site-packages" in location.parts and Path(sys.prefix) in location.parents,
            "Expected installed candidate")
    asyncio.run(observe(args.output))


if __name__ == "__main__":
    main()
