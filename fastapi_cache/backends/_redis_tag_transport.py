"""Private T2b transport, not yet connected to RedisBackend or tag APIs.

The admitted redis-py version is intentionally exact: the low-level pool
and connection behavior is part of the single-attempt proof.
"""

import asyncio
import logging
import math
import re
from typing import Any, Dict, Optional, Sequence, Union

import redis
from redis.asyncio.client import Redis
from redis.asyncio.connection import Connection, ConnectionPool
from redis.exceptions import ConnectionError

logger = logging.getLogger(__name__)

_QUALIFIED_CLIENT = "5.2.1"
_RUN_ID = re.compile(rb"[0-9a-f]{40}")
_SERVER_VERSION = re.compile(rb"7\.4\.[0-9]+")
_Argument = Union[str, bytes, int]


class _RedisTagConfigurationError(RuntimeError):
    """Unsupported or changed Redis deployment; no tagged mutation sent."""


def _timeout(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and value > 0


def _fields(data: object, separator: bytes, delimiter: bytes) -> Dict[bytes, bytes]:
    if type(data) is not bytes:
        raise _RedisTagConfigurationError("Unexpected Redis qualification response")
    result: Dict[bytes, bytes] = {}
    for line in data.split(separator):
        if delimiter in line:
            key, value = line.split(delimiter, 1)
            if key in result:
                raise _RedisTagConfigurationError("Ambiguous Redis qualification response")
            result[key] = value
    return result


class _RedisTagTransport:
    """Single-attempt EVAL over a borrowed, qualified standalone pool.

    Private callers supply reviewed, constant scripts. Connection retries
    may occur during checkout/handshake, before EVAL; no command retry
    wrapper or health-check retry is used for EVAL. Never close the pool.
    """

    def __init__(self, client: Any) -> None:
        self._client = client
        self._pool = self._validate_client()
        self._db = self._pool.connection_kwargs.get("db", 0)
        self._run_id: Optional[bytes] = None
        self._loop: Optional[asyncio.AbstractEventLoop] = None

    def _validate_client(self) -> Any:
        if redis.__version__ != _QUALIFIED_CLIENT or type(self._client) is not Redis:
            raise _RedisTagConfigurationError("Unsupported Redis tag client")
        pool = self._client.connection_pool
        if (
            type(pool) is not ConnectionPool
            or pool.connection_class is not Connection
            or self._client.single_connection_client
        ):
            raise _RedisTagConfigurationError("Unsupported Redis tag connection pool")
        options = pool.connection_kwargs
        timeout = options.get("socket_timeout")
        connect_timeout = options.get("socket_connect_timeout")
        if (
            options.get("decode_responses", False) is not False
            or options.get("protocol", 2) != 2
            or options.get("encoding", "utf-8") != "utf-8"
            or options.get("encoding_errors", "strict") != "strict"
            or type(options.get("db", 0)) is not int
            or options.get("db", 0) < 0
            or not _timeout(timeout)
            or (connect_timeout is not None and not _timeout(connect_timeout))
            or any(options.get(name) is not None for name in (
                "redis_connect_func", "credential_provider", "parser_class", "encoder_class",
            ))
        ):
            raise _RedisTagConfigurationError("Unsupported Redis tag connection settings")
        return pool

    async def _command(self, conn: Any, *args: _Argument) -> Any:
        if not conn.is_connected:
            raise ConnectionError("Redis tag connection is not connected")
        await conn.send_command(*args, check_health=False)
        return await conn.read_response(disable_decoding=True)

    async def _qualify(self, conn: Any) -> None:
        if (
            type(conn) is not Connection
            or conn.encoder.decode_responses
            or conn.protocol != 2
            or conn.db != self._db
        ):
            raise _RedisTagConfigurationError("Unexpected Redis tag connection")
        server = _fields(await self._command(conn, "INFO", "server"), b"\r\n", b":")
        replication = _fields(await self._command(conn, "INFO", "replication"), b"\r\n", b":")
        policy = await self._command(conn, "CONFIG", "GET", "maxmemory-policy")
        client = _fields(await self._command(conn, "CLIENT", "INFO"), b" ", b"=")
        run_id = server.get(b"run_id", b"")
        if (
            not _SERVER_VERSION.fullmatch(server.get(b"redis_version", b""))
            or server.get(b"redis_mode") != b"standalone"
            or not _RUN_ID.fullmatch(run_id)
            or replication.get(b"role") != b"master"
            or policy != [b"maxmemory-policy", b"noeviction"]
            or client.get(b"db") != str(self._db).encode("ascii")
            or client.get(b"resp", b"").strip() != b"2"
        ):
            raise _RedisTagConfigurationError("Unsupported Redis tag server")
        if self._run_id is not None and run_id != self._run_id:
            raise _RedisTagConfigurationError("Redis tag server identity changed")
        self._run_id = run_id

    async def eval_once(
        self, script: str, keys: Sequence[str], args: Sequence[_Argument],
    ) -> Any:
        # Revalidate local settings and the actual leased server on every
        # operation. Reject client reconfiguration rather than silently
        # changing the target database or pool.
        if self._validate_client() is not self._pool or self._pool.connection_kwargs.get("db", 0) != self._db:
            raise _RedisTagConfigurationError("Redis tag pool or database changed")
        loop = asyncio.get_running_loop()
        if self._loop is not None and loop is not self._loop:
            raise _RedisTagConfigurationError("Redis tag transport belongs to another event loop")
        self._loop = loop
        # Acquire ownership before the first await. The pinned concrete pool
        # checkout/release bookkeeping is synchronous within its coroutines.
        conn = self._pool.get_available_connection()
        quarantined = False
        try:
            await self._pool.ensure_connection(conn)
            await self._qualify(conn)
            return await self._command(conn, "EVAL", script, len(keys), *keys, *args)
        except BaseException:
            # An unread/partial reply cannot be handed to another borrower.
            # nowait=True avoids awaiting peer shutdown. If disconnect
            # itself fails, remove this exact connection from the pinned
            # pool rather than returning a potentially unread response.
            try:
                await conn.disconnect(nowait=True)
            except BaseException:
                quarantined = True
                self._pool._in_use_connections.discard(conn)
                try:
                    writer = conn._writer
                    if writer is not None:
                        writer.transport.abort()
                except Exception:
                    logger.warning("Redis tag connection abort failed")
                logger.warning("Redis tag connection quarantined")
            raise
        finally:
            if not quarantined:
                await self._pool.release(conn)
