from typing import List, Optional, Tuple, Union

from redis.asyncio.client import Redis
from redis.asyncio.cluster import RedisCluster

from fastapi_cache.backends._redis_tags import (
    _RedisTags,
    _RedisTicket,
    physical,
    reserved,
)
from fastapi_cache.types import Backend

_GLOB_METACHARACTERS = frozenset("*?[]\\")


def _escape_glob(value: str) -> str:
    return "".join(
        "\\" + character if character in _GLOB_METACHARACTERS else character
        for character in value
    )


def _matches_namespace(
    cache_key: Union[bytes, str], boundary: str, boundary_bytes: bytes
) -> bool:
    if isinstance(cache_key, bytes):
        return cache_key.startswith(boundary_bytes)
    return cache_key.startswith(boundary)


class RedisBackend(Backend):
    _SCAN_COUNT = 1000
    _UNLINK_BATCH_SIZE = 500

    def __init__(
        self, redis: Union["Redis[bytes]", "RedisCluster[bytes]"], *,
        enable_tags: bool = False,
    ) -> None:
        if type(enable_tags) is not bool:
            raise ValueError("enable_tags must be bool")
        self.redis = redis
        self.is_cluster: bool = isinstance(redis, RedisCluster)
        self._tags = _RedisTags(redis) if enable_tags else None

    def _tag_support(self) -> _RedisTags:
        if self._tags is None:
            raise ValueError("Redis tags are disabled")
        return self._tags

    async def _tag_lookup(
        self, key: str, tags: Tuple[str, ...], *, refresh: bool = False,
    ) -> Tuple[int, Optional[bytes], Optional[_RedisTicket]]:
        return await self._tag_support().lookup(key, tags, refresh=refresh)

    async def _tag_store(self, ticket: _RedisTicket, value: bytes, expire: int) -> bool:
        return await self._tag_support().store(ticket, value, expire)

    async def _tag_release(self, ticket: _RedisTicket) -> None:
        await self._tag_support().release(ticket)

    async def _tag_invalidate(self, scope: str, namespace: str, tags: Tuple[str, ...]) -> int:
        return await self._tag_support().invalidate(scope, namespace, tags)

    def _guard_reserved(self, key: str) -> None:
        if self._tags is not None and reserved(key):
            raise ValueError("Reserved Redis tag metadata key")

    async def get_with_ttl(self, key: str) -> Tuple[int, Optional[bytes]]:
        self._guard_reserved(key)
        if self._tags is not None and physical(key):
            return await self._tags.get(key)
        async with self.redis.pipeline(transaction=not self.is_cluster) as pipe:
            ttl, value = await pipe.ttl(key).get(key).execute()  # type: ignore[union-attr]
            # redis-py pipelines return a list. The public Backend contract
            # promises a tuple; preserve TTL and value without changing them.
            return (ttl, value)

    async def get(self, key: str) -> Optional[bytes]:
        self._guard_reserved(key)
        if self._tags is not None and physical(key):
            _, value = await self._tags.get(key)
            return value
        return await self.redis.get(key)  # type: ignore[union-attr]

    async def set(self, key: str, value: bytes, expire: Optional[int] = None) -> None:
        self._guard_reserved(key)
        if self._tags is not None and physical(key):
            await self._tags.set(key, value, expire)
            return
        await self.redis.set(key, value, ex=expire)  # type: ignore[union-attr]

    async def clear(self, namespace: Optional[str] = None, key: Optional[str] = None) -> int:
        if self._tags is not None:
            if namespace:
                self._guard_reserved(namespace)
                await self._tags.fence(namespace)
                return await self._clear_namespace(namespace)
            if key:
                self._guard_reserved(key)
                return await self._tags.clear([key], fence=True)
            await self._tags.fence("")
            return 0
        if namespace:
            if self.is_cluster:
                raise NotImplementedError(
                    "Redis Cluster namespace clearing is not supported; "
                    "use clear(key=...) or flush the database out of band"
                )
            return await self._clear_namespace(namespace)
        if key:
            return await self._unlink([key])
        return 0

    async def _clear_namespace(self, namespace: str) -> int:
        encoder = self.redis.get_encoder()  # type: ignore[union-attr]
        boundary = namespace + ":"
        boundary_bytes = bytes(encoder.encode(boundary))
        pattern = f"{_escape_glob(namespace)}:*"
        count = 0
        batch: List[Union[bytes, str]] = []
        async for cache_key in self.redis.scan_iter(  # type: ignore[union-attr]
            match=pattern, count=self._SCAN_COUNT
        ):
            if not _matches_namespace(cache_key, boundary, boundary_bytes):
                continue
            batch.append(cache_key)
            if len(batch) >= self._UNLINK_BATCH_SIZE:
                count += await self._clear_batch(batch, namespace)
                batch.clear()
        if batch:
            count += await self._clear_batch(batch, namespace)
        return count

    async def _clear_batch(self, keys: List[Union[bytes, str]], namespace: str) -> int:
        if self._tags is not None:
            # Binary keys outside the app envelope can be valid legacy
            # keys. The opted-in protocol requires UTF-8 raw clear keys.
            decoded = [key.decode("utf-8") if isinstance(key, bytes) else key for key in keys]
            return await self._tags.clear(decoded, namespace=namespace)
        return await self._unlink(keys)

    async def _unlink(self, keys: List[Union[bytes, str]]) -> int:
        unlink = getattr(self.redis, "unlink", None)
        if unlink is None:
            return await self.redis.delete(*keys)  # type: ignore[union-attr]
        return await unlink(*keys)  # type: ignore[no-any-return]
