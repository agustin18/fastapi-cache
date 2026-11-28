from __future__ import annotations

import asyncio
import datetime
import importlib
from typing import TYPE_CHECKING, Any, Dict, List, Optional, Tuple

import pytest

if TYPE_CHECKING:
    from fastapi_cache.backends.dynamodb import DynamoBackend


class FakeDynamoClient:
    """Minimal aiobotocore DynamoDB client that records calls."""

    def __init__(self) -> None:
        self.items: Dict[str, Dict[str, Any]] = {}
        self.calls: List[Tuple[str, str, Dict[str, Any]]] = []

    async def get_item(
        self, *, TableName: str, Key: Dict[str, Any]
    ) -> Dict[str, Any]:
        self.calls.append(("get_item", TableName, Key))
        item = self.items.get(Key["key"]["S"])
        if item is None:
            return {}
        return {"Item": item}

    async def put_item(
        self, *, TableName: str, Item: Dict[str, Any]
    ) -> Dict[str, Any]:
        self.calls.append(("put_item", TableName, Item))
        self.items[Item["key"]["S"]] = Item
        return {}


@pytest.fixture
def dynamodb_backend_cls() -> Any:
    pytest.importorskip("aiobotocore")
    from fastapi_cache.backends.dynamodb import DynamoBackend

    return DynamoBackend


@pytest.fixture
def client() -> FakeDynamoClient:
    return FakeDynamoClient()


@pytest.fixture
def backend(client: FakeDynamoClient, dynamodb_backend_cls: Any) -> Any:
    instance = dynamodb_backend_cls(table_name="cache", region="eu-west-1")
    instance.client = client
    return instance


def test_get_miss_returns_none(backend: DynamoBackend) -> None:
    assert asyncio.run(backend.get("app:missing")) is None


def test_set_writes_key_and_value_attributes(
    backend: DynamoBackend, client: FakeDynamoClient
) -> None:
    asyncio.run(backend.set("app:key", b"value"))

    _, table_name, item = client.calls[-1]
    assert table_name == "cache"
    assert item["key"] == {"S": "app:key"}
    assert item["value"] == {"B": b"value"}
    assert "ttl" not in item


def test_set_with_expire_writes_ttl_attribute(
    backend: DynamoBackend, client: FakeDynamoClient
) -> None:
    before = int(datetime.datetime.now().timestamp())
    asyncio.run(backend.set("app:key", b"value", expire=60))
    after = int(datetime.datetime.now().timestamp())

    _, _, item = client.calls[-1]
    ttl = int(item["ttl"]["N"])
    assert before + 60 <= ttl <= after + 60


def test_get_returns_stored_value(backend: DynamoBackend) -> None:
    async def run() -> Optional[bytes]:
        await backend.set("app:key", b"value", expire=60)
        return await backend.get("app:key")

    assert asyncio.run(run()) == b"value"


def test_get_with_ttl_returns_remaining_seconds(backend: DynamoBackend) -> None:
    async def run() -> Tuple[int, Optional[bytes]]:
        await backend.set("app:key", b"value", expire=60)
        return await backend.get_with_ttl("app:key")

    ttl, value = asyncio.run(run())

    assert 55 <= ttl <= 60
    assert value == b"value"


def test_get_with_ttl_returns_minus_one_without_expire(
    backend: DynamoBackend,
) -> None:
    async def run() -> Tuple[int, Optional[bytes]]:
        await backend.set("app:key", b"value")
        return await backend.get_with_ttl("app:key")

    ttl, value = asyncio.run(run())

    assert ttl == -1
    assert value == b"value"


def test_get_with_ttl_treats_expired_entry_as_miss(
    backend: DynamoBackend, client: FakeDynamoClient
) -> None:
    client.items["app:key"] = {
        "key": {"S": "app:key"},
        "value": {"B": b"value"},
        "ttl": {"N": "1"},
    }

    ttl, value = asyncio.run(backend.get_with_ttl("app:key"))

    assert ttl == 0
    assert value is None


def test_get_with_ttl_miss_returns_zero_and_none(
    backend: DynamoBackend,
) -> None:
    ttl, value = asyncio.run(backend.get_with_ttl("app:missing"))

    assert ttl == 0
    assert value is None


def test_clear_is_not_implemented(backend: DynamoBackend) -> None:
    with pytest.raises(NotImplementedError):
        asyncio.run(backend.clear())

    with pytest.raises(NotImplementedError):
        asyncio.run(backend.clear(namespace="app"))

    with pytest.raises(NotImplementedError):
        asyncio.run(backend.clear(key="app:key"))


@pytest.mark.parametrize("expire", [-1, 0, 1])
def test_direct_and_ttl_reads_agree_at_deadline(
    backend: DynamoBackend, client: FakeDynamoClient,
    monkeypatch: pytest.MonkeyPatch, expire: int,
) -> None:
    module = importlib.import_module("fastapi_cache.backends.dynamodb")
    now = [1000]
    monkeypatch.setattr(module, "_now", lambda: now[0])

    async def verify() -> None:
        await backend.set("key", b"", expire=expire)
        assert client.items["key"]["ttl"] == {"N": str(1000 + expire)}
        if expire > 0:
            assert await backend.get("key") == b""
            assert await backend.get_with_ttl("key") == (expire, b"")
            now[0] += expire
        assert await backend.get("key") is None
        assert await backend.get_with_ttl("key") == (0, None)
        # DynamoDB may retain the expired item; reads must still miss.
        assert "key" in client.items
        await backend.set("key", b"fresh", expire=None)
        assert "ttl" not in client.items["key"]
        assert await backend.get("key") == b"fresh"
        assert await backend.get_with_ttl("key") == (-1, b"fresh")

    asyncio.run(verify())


def test_direct_expired_read_does_not_delete_item(
    backend: DynamoBackend, client: FakeDynamoClient,
) -> None:
    client.items["key"] = {"value": {"B": b"old"}, "ttl": {"N": "1"}}
    assert asyncio.run(backend.get("key")) is None
    assert "key" in client.items
    assert [call[0] for call in client.calls] == ["get_item"]
