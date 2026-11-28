"""Private Python boundary for bounded Redis tags."""

import logging
import re
import uuid
from dataclasses import dataclass
from typing import Any, Optional, Sequence, Tuple, Union, cast

from fastapi_cache.backends._redis_tag_scripts import KEYS, MAGIC, ROOT, SCRIPT
from fastapi_cache.backends._redis_tag_transport import (
    _Argument,
    _RedisTagTransport,
)
from fastapi_cache.tags import normalize_tags, validate_tag_ttl

logger = logging.getLogger(__name__)
_PHYSICAL = re.compile(r"(__fastapi_cache_app_v1__:[a-z0-9][a-z0-9_-]{0,63}):[0-9a-f]{64}:[0-9a-f]{64}")
_SCOPE = re.compile(r"__fastapi_cache_app_v1__:[a-z0-9][a-z0-9_-]{0,63}(?::[0-9a-f]{64})?")
_HEX = re.compile(rb"[0-9a-f]{32}")


def reserved(key: str) -> bool:
    return key == ROOT or key.startswith(ROOT + ":")


def physical(key: str) -> bool:
    return _PHYSICAL.fullmatch(key) is not None


def fence_scope(boundary: str) -> str:
    if _SCOPE.fullmatch(boundary) or physical(boundary):
        return ":".join(boundary.split(":")[:2])
    # A conservative global fence for ambiguous raw clear operations.
    return ""


def _token() -> str:
    return uuid.uuid4().hex


@dataclass(frozen=True, repr=False)
class _RedisTicket:
    token: str
    incarnation: str
    key: str
    tags: Tuple[str, ...]


def _read(reply: Any) -> Tuple[int, Optional[bytes]]:
    if (
        not isinstance(reply, list) or len(reply) != 2
        or type(reply[0]) is not int or reply[0] < -1
        or (reply[1] is not None and type(reply[1]) is not bytes)
    ):
        raise RuntimeError("Invalid Redis tag reply")
    return reply[0], reply[1]


class _RedisTags:
    def __init__(self, redis: Any) -> None:
        self.transport = _RedisTagTransport(redis)

    async def _call(
        self, op: str, *, token: str = "", key: str = "", ns: str = "",
        scope: str = "", tags: Tuple[str, ...] = (), ttl: _Argument = "",
        payload: bytes = b"", extra: Sequence[_Argument] = (),
    ) -> Any:
        return await self.transport.eval_once(
            SCRIPT, KEYS,
            [op, _token(), token, key, ns, scope, ",".join(tags), ttl, payload, *extra],
        )

    async def lookup(
        self, key: str, tags: Tuple[str, ...], *, refresh: bool = False,
    ) -> Tuple[int, Optional[bytes], Optional[_RedisTicket]]:
        sc = fence_scope(key)
        token = _token()
        reply = await self._call(
            "lookup", token=token, key=key, ns=key.rsplit(":", 1)[0],
            scope=sc, tags=normalize_tags(tags), ttl=int(refresh),
        )
        if not isinstance(reply, list) or len(reply) != 3:
            raise RuntimeError("Invalid Redis tag lookup reply")
        ttl, value = _read(reply[:2])
        inc = reply[2]
        if inc is None:
            return ttl, value, None
        if type(inc) is not bytes or not _HEX.fullmatch(inc) or ttl != 0 or value is not None:
            raise RuntimeError("Invalid Redis tag ticket reply")
        return 0, None, _RedisTicket(token, inc.decode("ascii"), key, tags)

    async def store(self, ticket: _RedisTicket, value: bytes, expire: int) -> bool:
        if type(ticket) is not _RedisTicket:
            raise ValueError("Invalid Redis tag ticket")
        validate_tag_ttl(expire, maximum=3600)
        if len(value) > 262144:
            return False
        reply = await self._call(
            "store", token=ticket.token, key=ticket.key,
            ns=ticket.key.rsplit(":", 1)[0], scope=fence_scope(ticket.key),
            tags=ticket.tags, ttl=expire, payload=value, extra=(ticket.incarnation,),
        )
        return bool(self._count(reply, 1))

    async def release(self, ticket: _RedisTicket) -> None:
        try:
            await self._call("release", token=ticket.token, extra=(ticket.incarnation,))
        except Exception as exc:
            # Do not mask an endpoint/encoder error. Server ticket TTL is
            # authoritative on lost cleanup. Cancellation is not swallowed.
            logger.warning("Redis tag ticket release failed (%s)", type(exc).__name__)

    @staticmethod
    def _count(reply: Any, maximum: int) -> int:
        if type(reply) is not int or not 0 <= reply <= maximum:
            raise RuntimeError("Invalid Redis tag count reply")
        return cast(int, reply)

    async def invalidate(self, scope: str, ns: str, tags: Tuple[str, ...]) -> int:
        return self._count(await self._call(
            "invalidate", scope=scope, ns=ns, tags=normalize_tags(tags),
        ), 4096)

    async def get(self, key: str) -> Tuple[int, Optional[bytes]]:
        return _read(await self._call("rawget", key=key))

    async def set(self, key: str, value: bytes, expire: Optional[int]) -> None:
        if value.startswith(MAGIC):
            raise ValueError("Reserved tagged payload prefix")
        await self._call("rawset", key=key, payload=value, ttl="" if expire is None else expire)

    async def fence(self, boundary: str) -> None:
        await self._call("fence", scope=fence_scope(boundary))

    async def clear(
        self, keys: Sequence[Union[str, bytes]], *, namespace: str = "",
        boundary: Optional[str] = None,
    ) -> int:
        return self._count(await self._call(
            "clear", ns=namespace, scope=fence_scope(boundary) if boundary is not None else "",
            ttl=int(boundary is not None), extra=keys,
        ), len(keys))
