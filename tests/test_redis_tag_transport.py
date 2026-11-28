"""T2b transport tests: real TCP frames, no cache tag API is enabled."""

import asyncio
import os
import uuid
from typing import Any, List, Optional
from urllib.parse import urlsplit

import pytest


def _imports() -> Any:
    redis = pytest.importorskip("redis")
    if redis.__version__ != "5.2.1":
        if os.environ.get("REQUIRE_TAG_TRANSPORT") == "1":
            pytest.fail("T2b requires redis-py 5.2.1")
        pytest.skip("T2b transport is qualified only on redis-py 5.2.1")
    from fastapi_cache.backends import _redis_tag_transport
    return _redis_tag_transport


async def _frame(reader: asyncio.StreamReader) -> bytes:
    line = await reader.readline()
    if not line:
        raise EOFError
    if line.startswith(b"$"):
        size = int(line[1:])
        return line + (await reader.readexactly(size + 2) if size >= 0 else b"")
    if line.startswith(b"*"):
        count = int(line[1:])
        parts = [await _frame(reader) for _ in range(max(count, 0))]
        return line + b"".join(parts)
    return line


def _bulk(data: bytes) -> bytes:
    return b"$" + str(len(data)).encode() + b"\r\n" + data + b"\r\n"


async def _command(reader: asyncio.StreamReader) -> List[bytes]:
    count = await reader.readline()
    if not count:
        raise EOFError
    assert count.startswith(b"*")
    result = []
    for _ in range(int(count[1:])):
        size = await reader.readline()
        assert size.startswith(b"$")
        result.append((await reader.readexactly(int(size[1:]) + 2))[:-2])
    return result


class _Wire:
    """RESP2 test server or fault relay to a disposable real Redis service."""

    def __init__(self, upstream: Optional[str] = None) -> None:
        self.upstream = upstream
        self.mode = "ok"
        self.version = b"7.4.12"
        self.run_id = b"a" * 40
        self.role = b"master"
        self.policy = b"noeviction"
        self.server_mode = b"standalone"
        self.db = b"0"
        self.resp = b"2"
        self.evals = 0
        self.committed = asyncio.Event()
        self.release = asyncio.Event()
        self.connections: List[asyncio.StreamWriter] = []
        self.tasks: List[asyncio.Task[Any]] = []

    async def serve(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        self.connections.append(writer)
        upstream_writer = None
        try:
            if self.upstream is not None:
                parsed = urlsplit(self.upstream)
                upstream_reader, upstream_writer = await asyncio.open_connection(parsed.hostname, parsed.port)
            while True:
                args = await _command(reader)
                command = args[0].upper()
                if upstream_writer is not None:
                    upstream_writer.write(b"*" + str(len(args)).encode() + b"\r\n" + b"".join(map(_bulk, args)))
                    await upstream_writer.drain()
                    reply = await _frame(upstream_reader)
                elif args[:2] == [b"INFO", b"server"]:
                    reply = _bulk(b"redis_version:" + self.version + b"\r\nredis_mode:" + self.server_mode + b"\r\nrun_id:" + self.run_id + b"\r\n")
                elif args[:2] == [b"INFO", b"replication"]:
                    reply = _bulk(b"role:" + self.role + b"\r\n")
                elif command == b"CONFIG":
                    reply = b"*2\r\n" + _bulk(b"maxmemory-policy") + _bulk(self.policy)
                elif args[:2] == [b"CLIENT", b"INFO"]:
                    reply = _bulk(b"id=1 db=" + self.db + b" resp=" + self.resp + b"\r\n")
                elif command == b"EVAL":
                    reply = b":1\r\n"
                else:
                    reply = b"+OK\r\n"
                if command == b"EVAL":
                    self.evals += 1
                    self.committed.set()
                    if self.mode == "drop":
                        return
                    if self.mode == "hold":
                        await self.release.wait()
                        return
                writer.write(reply)
                await writer.drain()
        except (EOFError, asyncio.IncompleteReadError, ConnectionError):
            return
        finally:
            writer.close()
            if upstream_writer is not None:
                upstream_writer.close()

    def connect(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        self.tasks.append(asyncio.create_task(self.serve(reader, writer)))

    async def close(self) -> None:
        self.release.set()
        for writer in self.connections:
            writer.close()
        if self.tasks:
            await asyncio.gather(*self.tasks)


async def _exercise(mode: str, upstream: Optional[str] = None) -> None:
    mod = _imports()
    from redis.asyncio import Redis
    from redis.asyncio.retry import Retry
    from redis.backoff import NoBackoff
    from redis.exceptions import ConnectionError as RedisConnectionError
    from redis.exceptions import TimeoutError as RedisTimeoutError

    wire = _Wire(upstream)
    server = await asyncio.start_server(wire.connect, "127.0.0.1", 0)
    assert server.sockets is not None
    port = server.sockets[0].getsockname()[1]
    client = Redis(host="127.0.0.1", port=port, socket_timeout=1.0,
                   retry=Retry(NoBackoff(), 3), retry_on_error=[RedisConnectionError, RedisTimeoutError],
                   max_connections=1)
    direct = Redis.from_url(upstream) if upstream else None
    key = "t2b-transport:" + uuid.uuid4().hex
    transport = mod._RedisTagTransport(client)
    script = "return redis.call('INCR', KEYS[1])"
    wire.mode = "hold" if mode in ("cancel", "timeout") else mode
    try:
        if mode == "ok":
            assert await transport.eval_once(script, [key], []) == 1
        elif mode == "drop":
            with pytest.raises(RedisConnectionError):
                await transport.eval_once(script, [key], [])
        elif mode == "timeout":
            with pytest.raises(RedisTimeoutError):
                await transport.eval_once(script, [key], [])
        else:
            task = asyncio.create_task(transport.eval_once(script, [key], []))
            await asyncio.wait_for(wire.committed.wait(), 5)
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
        assert wire.evals == 1
        if direct is not None:
            assert await direct.get(key) == b"1"
        assert not client.connection_pool._in_use_connections
        # A subsequent explicit operation can reuse the pool; it is not
        # an automatic retry of the prior mutation.
        wire.mode = "ok"
        wire.release.set()
        expected = 2 if direct is not None else 1
        assert await transport.eval_once(script, [key], []) == expected
        assert wire.evals == 2
    finally:
        await client.aclose()
        if direct is not None:
            await direct.delete(key)
            await direct.aclose()
        server.close()
        await server.wait_closed()
        await wire.close()


@pytest.mark.parametrize("mode", ["ok", "drop", "timeout", "cancel"])
def test_single_attempt_wire(mode: str) -> None:
    asyncio.run(_exercise(mode))


@pytest.mark.parametrize("mode", ["ok", "drop", "timeout", "cancel"])
def test_single_attempt_real_redis(mode: str) -> None:
    _imports()
    url = os.environ.get("T2B_REDIS_URL")
    if not url:
        if os.environ.get("REQUIRE_TAG_TRANSPORT") == "1":
            pytest.fail("T2B_REDIS_URL required")
        pytest.skip("dedicated Redis transport service not configured")
    parsed = urlsplit(url)
    if parsed.scheme != "redis" or parsed.hostname != "127.0.0.1" or parsed.path != "/0" or parsed.port is None or parsed.username or parsed.password or parsed.query or parsed.fragment:
        pytest.fail("Use dedicated loopback Redis DB0")
    asyncio.run(_exercise(mode, url))


def test_local_qualification_and_changed_configuration(monkeypatch: pytest.MonkeyPatch) -> None:
    mod = _imports()
    from redis.asyncio import Redis
    from redis.asyncio.connection import BlockingConnectionPool

    async def verify() -> None:
        options: List[Any] = [
            Redis(decode_responses=True, socket_timeout=1),
            Redis(protocol=3, socket_timeout=1),
            Redis(socket_timeout=None),
            Redis(socket_timeout=1, socket_connect_timeout=0),
            Redis(socket_timeout=1, encoding="ascii"),
            Redis(socket_timeout=1, encoding_errors="ignore"),
            Redis(socket_timeout=1, db=-1),
            Redis(socket_timeout=1, single_connection_client=True),
            Redis(connection_pool=BlockingConnectionPool(socket_timeout=1)),
        ]
        for client in options:
            try:
                with pytest.raises(mod._RedisTagConfigurationError):
                    mod._RedisTagTransport(client)
            finally:
                await client.aclose()
        with pytest.raises(mod._RedisTagConfigurationError):
            mod._RedisTagTransport(object())
        client = Redis(socket_timeout=1)
        try:
            transport = mod._RedisTagTransport(client)
            with monkeypatch.context() as patch:
                patch.setattr(mod.redis, "__version__", "0.0")
                with pytest.raises(mod._RedisTagConfigurationError):
                    mod._RedisTagTransport(client)
            client.connection_pool.connection_kwargs["db"] = 1
            with pytest.raises(mod._RedisTagConfigurationError, match="database changed"):
                await transport.eval_once("return 1", [], [])
        finally:
            await client.aclose()

    asyncio.run(verify())


@pytest.mark.parametrize(("field", "bad"), [
    ("version", b"7.2.0"), ("server_mode", b"cluster"), ("role", b"slave"),
    ("policy", b"allkeys-lru"), ("db", b"1"), ("resp", b"3"), ("run_id", b"invalid"),
])
def test_server_rejected_before_eval(field: str, bad: bytes) -> None:
    mod = _imports()
    from redis.asyncio import Redis

    async def verify() -> None:
        wire = _Wire()
        setattr(wire, field, bad)
        server = await asyncio.start_server(wire.connect, "127.0.0.1", 0)
        assert server.sockets is not None
        client = Redis(host="127.0.0.1", port=server.sockets[0].getsockname()[1], socket_timeout=1)
        try:
            transport = mod._RedisTagTransport(client)
            with pytest.raises(mod._RedisTagConfigurationError, match="Unsupported Redis tag server"):
                await transport.eval_once("return 1", [], [])
            assert wire.evals == 0
            assert not client.connection_pool._in_use_connections
        finally:
            await client.aclose()
            server.close()
            await server.wait_closed()
            await wire.close()

    asyncio.run(verify())


def test_identity_change_and_loop_rejected() -> None:
    mod = _imports()
    from redis.asyncio import Redis

    transport: Any = None

    async def verify() -> None:
        nonlocal transport
        wire = _Wire()
        server = await asyncio.start_server(wire.connect, "127.0.0.1", 0)
        assert server.sockets is not None
        client = Redis(host="127.0.0.1", port=server.sockets[0].getsockname()[1], socket_timeout=1)
        try:
            transport = mod._RedisTagTransport(client)
            assert await transport.eval_once("return 1", [], []) == 1
            wire.run_id = b"b" * 40
            with pytest.raises(mod._RedisTagConfigurationError, match="identity changed"):
                await transport.eval_once("return 1", [], [])
            assert wire.evals == 1
        finally:
            await client.aclose()
            server.close()
            await server.wait_closed()
            await wire.close()

    asyncio.run(verify())

    async def other_loop() -> None:
        with pytest.raises(mod._RedisTagConfigurationError, match="event loop"):
            await transport.eval_once("return 1", [], [])

    asyncio.run(other_loop())


def test_invalid_response_and_connection_checks() -> None:
    mod = _imports()
    from redis.asyncio import Redis
    from redis.exceptions import ConnectionError as RedisConnectionError

    with pytest.raises(mod._RedisTagConfigurationError, match="Unexpected"):
        mod._fields("not bytes", b" ", b"=")
    with pytest.raises(mod._RedisTagConfigurationError, match="Ambiguous"):
        mod._fields(b"db=1 db=2", b" ", b"=")

    async def verify() -> None:
        client = Redis(socket_timeout=1)
        transport = mod._RedisTagTransport(client)
        try:
            with pytest.raises(mod._RedisTagConfigurationError, match="Unexpected Redis tag connection"):
                await transport._qualify(object())
            conn = client.connection_pool.get_available_connection()
            try:
                with pytest.raises(RedisConnectionError, match="not connected"):
                    await transport._command(conn, "EVAL", "return 1", 0)
            finally:
                await client.connection_pool.release(conn)
        finally:
            await client.aclose()

    asyncio.run(verify())


def test_failed_disconnect_quarantines_connection(monkeypatch: pytest.MonkeyPatch) -> None:
    mod = _imports()
    from redis.asyncio import Redis
    from redis.asyncio.connection import Connection

    async def verify(abort_fails: bool) -> None:
        wire = _Wire()
        wire.role = b"slave"
        server = await asyncio.start_server(wire.connect, "127.0.0.1", 0)
        assert server.sockets is not None
        client = Redis(host="127.0.0.1", port=server.sockets[0].getsockname()[1], socket_timeout=1)
        original = Connection.disconnect
        connections: List[Any] = []

        async def failed_disconnect(conn: Any, *args: Any, **kwargs: Any) -> None:
            connections.append(conn)
            if abort_fails:
                def abort() -> None:
                    raise RuntimeError("synthetic abort failure")
                monkeypatch.setattr(conn._writer.transport, "abort", abort)
            raise RuntimeError("synthetic disconnect failure")

        try:
            transport = mod._RedisTagTransport(client)
            with monkeypatch.context() as patch:
                patch.setattr(Connection, "disconnect", failed_disconnect)
                with pytest.raises(mod._RedisTagConfigurationError, match="Unsupported Redis tag server"):
                    await transport.eval_once("return 1", [], [])
            assert wire.evals == 0
            assert not client.connection_pool._in_use_connections
            assert not client.connection_pool._available_connections
            assert len(connections) == 1
            await original(connections[0], nowait=True)
            wire.role = b"master"
            assert await transport.eval_once("return 1", [], []) == 1
        finally:
            await client.aclose()
            server.close()
            await server.wait_closed()
            await wire.close()

    asyncio.run(verify(False))
    asyncio.run(verify(True))
