"""In-process cache with optional bounded, per-instance LRU capacity.

Unbounded default preserves lazy expiration; exact TTL boundaries expire
when the integer-second deadline is reached (no zero-TTL stale reads).
Bounded writes use an indexed min-heap for expiry and an OrderedDict
for recency: O(log capacity), no full-store scans on ordinary writes.
"""

import asyncio
import time
from asyncio import Lock
from contextlib import asynccontextmanager
from dataclasses import dataclass
from threading import Lock as ThreadLock
from typing import AsyncIterator, Dict, List, Optional, OrderedDict, Set, Tuple

from fastapi_cache.types import Backend


@dataclass
class Value:
    data: bytes
    ttl_ts: Optional[int]


class _ExpirationIndex:
    """Exact (no stale entries) indexed min-heap of (expiry, key).

    Unlike a lazy heap with generation tombstones, this needs at most
    one heap entry per live cache key; overwrites and evictions remove
    the old expiry in O(log n), without periodic O(n) heap compaction.
    """

    def __init__(self) -> None:
        self._heap: List[Tuple[int, str]] = []
        self._positions: Dict[str, int] = {}

    def __len__(self) -> int:
        return len(self._heap)

    def _swap(self, left: int, right: int) -> None:
        items = self._heap
        items[left], items[right] = items[right], items[left]
        self._positions[items[left][1]] = left
        self._positions[items[right][1]] = right

    def _sift_up(self, index: int) -> None:
        while index:
            parent = (index - 1) // 2
            if self._heap[parent] <= self._heap[index]:
                return
            self._swap(parent, index)
            index = parent

    def _sift_down(self, index: int) -> None:
        length = len(self._heap)
        while True:
            left = index * 2 + 1
            if left >= length:
                return
            right = left + 1
            smallest = left
            if right < length and self._heap[right] < self._heap[left]:
                smallest = right
            if self._heap[index] <= self._heap[smallest]:
                return
            self._swap(index, smallest)
            index = smallest

    def discard(self, key: str) -> None:
        index = self._positions.pop(key, None)
        if index is None:
            return
        last = self._heap.pop()
        if index == len(self._heap):
            return
        self._heap[index] = last
        self._positions[last[1]] = index
        if index and self._heap[index] < self._heap[(index - 1) // 2]:
            self._sift_up(index)
        else:
            self._sift_down(index)

    def update(self, key: str, expires_at: Optional[int]) -> None:
        self.discard(key)
        if expires_at is None:
            return
        index = len(self._heap)
        self._heap.append((expires_at, key))
        self._positions[key] = index
        self._sift_up(index)

    def oldest_expired(self, now: int) -> Optional[str]:
        if self._heap and self._heap[0][0] <= now:
            return self._heap[0][1]
        return None


_MAX_TAGGED_ENTRIES = 10_000
_MAX_TAG_TICKETS = 1_024


@dataclass(eq=False, repr=False)
class _TagTicket:
    """Identity-based admission token; never reused across lookups."""

    key: str
    tags: Tuple[str, ...]
    scope: str
    valid: bool = True


class _TagLoopError(RuntimeError):
    """Tagged storage is permanently bound to one event loop."""


class InMemoryBackend(Backend):
    def __init__(self, *, max_entries: Optional[int] = None) -> None:
        if max_entries is not None and (
            isinstance(max_entries, bool)
            or not isinstance(max_entries, int)
            or max_entries < 1
        ):
            raise ValueError("max_entries must be a positive integer or None")
        # Capacity is fixed at construction: runtime resizing would require
        # coordinated eviction and index rebuilding under the async lock.
        self._max_entries = max_entries
        self._store: Dict[str, Value] = {}
        self._recency: Optional[OrderedDict[str, None]] = (
            OrderedDict() if max_entries is not None else None
        )
        self._expiry_index: Optional[_ExpirationIndex] = (
            _ExpirationIndex() if max_entries is not None else None
        )
        self._lock: Optional[Lock] = None
        self._tags_by_key: Dict[str, Tuple[str, ...]] = {}
        self._keys_by_tag: Dict[Tuple[str, str], Set[str]] = {}
        self._tag_tickets: Set[_TagTicket] = set()
        self._tag_loop: Optional[asyncio.AbstractEventLoop] = None
        self._loop_guard = ThreadLock()
        self._active_loops: Dict[asyncio.AbstractEventLoop, int] = {}

    @property
    def max_entries(self) -> Optional[int]:
        """Immutable per-instance entry cap, or None for legacy unbounded mode."""
        return self._max_entries

    def _get_lock(self) -> Lock:
        if self._lock is None:
            self._lock = Lock()
        return self._lock

    def _bind_tag_loop(self) -> None:
        self._require_tag_capacity()
        loop = asyncio.get_running_loop()
        with self._loop_guard:
            if (
                self._tag_loop is not None and self._tag_loop is not loop
            ) or any(active is not loop for active in self._active_loops):
                raise _TagLoopError("Tagged backend belongs to another event loop")
            if (
                self._tag_loop is None
                and not self._active_loops
                and self._lock is not None
                and not self._lock.locked()
            ):
                # No admitted operations or waiters: discard an idle lock
                # that may have been bound to an earlier legacy event loop
                # (notably CPython 3.8). Keep the payload and indexes.
                self._lock = None
            self._tag_loop = loop

    @asynccontextmanager
    async def _operation(self) -> AsyncIterator[None]:
        # Unbounded legacy stores cannot enable tags. Keep their original
        # lock path; bounded stores track admission even before opt-in so
        # first binding cannot race a pending operation on another loop.
        if self.max_entries is None:
            async with self._get_lock():
                yield
            return
        loop = asyncio.get_running_loop()
        with self._loop_guard:
            if self._tag_loop is not None and self._tag_loop is not loop:
                raise _TagLoopError("Tagged backend belongs to another event loop")
            self._active_loops[loop] = self._active_loops.get(loop, 0) + 1
        try:
            async with self._get_lock():
                yield
        finally:
            with self._loop_guard:
                remaining = self._active_loops[loop] - 1
                if remaining:
                    self._active_loops[loop] = remaining
                else:
                    del self._active_loops[loop]

    @property
    def _now(self) -> int:
        return int(time.time())

    def _remove_tags(self, key: str) -> None:
        tags = self._tags_by_key.pop(key, ())
        if tags:
            namespace = key.rsplit(":", 1)[0]
            for tag in tags:
                bucket_key = (namespace, tag)
                bucket = self._keys_by_tag.get(bucket_key)
                if bucket is not None:
                    bucket.discard(key)
                    if not bucket:
                        del self._keys_by_tag[bucket_key]

    def _discard(self, key: str) -> None:
        self._remove_tags(key)
        self._store.pop(key, None)
        if self._recency is not None:
            self._recency.pop(key, None)
        if self._expiry_index is not None:
            self._expiry_index.discard(key)

    def _get(self, key: str) -> Optional[Value]:
        v = self._store.get(key)
        if v:
            if v.ttl_ts is not None and v.ttl_ts <= self._now:
                self._discard(key)
            else:
                if self._recency is not None:
                    self._recency.move_to_end(key)
                return v
        return None

    async def get_with_ttl(self, key: str) -> Tuple[int, Optional[bytes]]:
        async with self._operation():
            v = self._get(key)
            if v:
                if v.ttl_ts is None:
                    return -1, v.data
                return v.ttl_ts - self._now, v.data
            return 0, None

    async def get(self, key: str) -> Optional[bytes]:
        async with self._operation():
            v = self._get(key)
            if v:
                return v.data
            return None

    def _capacity_victim(self, key: str, now: int) -> Optional[str]:
        if (
            self._recency is None or self.max_entries is None
            or key in self._store or len(self._store) < self.max_entries
        ):
            return None
        # Select exactly the normal capacity victim: expiry first, then LRU.
        assert self._expiry_index is not None  # noqa: S101
        expired = self._expiry_index.oldest_expired(now)
        return expired if expired is not None else next(iter(self._recency))

    def _set_locked(
        self, key: str, value: bytes, expire: Optional[int],
        now: int, victim: Optional[str],
    ) -> None:
        # A raw overwrite cannot inherit old tagged membership.
        self._remove_tags(key)
        ttl_ts = None if expire is None else now + expire
        if victim is not None:
            self._discard(victim)
        self._store[key] = Value(value, ttl_ts)
        if self._recency is not None:
            self._recency[key] = None
            self._recency.move_to_end(key)
        if self._expiry_index is not None:
            self._expiry_index.update(key, ttl_ts)

    async def set(self, key: str, value: bytes, expire: Optional[int] = None) -> None:
        async with self._operation():
            now = self._now
            self._set_locked(key, value, expire, now, self._capacity_victim(key, now))

    def _require_tag_capacity(self) -> int:
        if self.max_entries is None:
            raise ValueError("Tags require bounded InMemory storage")
        return min(self.max_entries, _MAX_TAGGED_ENTRIES)

    async def _tag_lookup(
        self, key: str, tags: Tuple[str, ...], *, refresh: bool = False
    ) -> Tuple[int, Optional[bytes], Optional[_TagTicket]]:
        """Private T1 primitive; caller supplies canonical physical key/tags.

        A HIT has no ticket. A miss without a ticket must compute uncached.
        Forced refresh admits a new writer even when a live value exists.
        """
        self._bind_tag_loop()
        if not 1 <= len(tags) <= 8:
            raise ValueError("Invalid tag count")
        async with self._operation():
            if not refresh and self._tags_by_key.get(key) == tags:
                value = self._get(key)
                if value is not None and value.ttl_ts is not None:
                    remaining = value.ttl_ts - self._now
                    if remaining > 0:
                        return remaining, value.data, None
                    self._discard(key)
            if len(self._tag_tickets) >= _MAX_TAG_TICKETS:
                return 0, None, None
            ticket = _TagTicket(key, tags, key.rsplit(":", 2)[0])
            self._tag_tickets.add(ticket)
            return 0, None, ticket

    def _tag_release(self, ticket: _TagTicket) -> None:
        # Called in finally on the owning event loop. No await: repeated
        # cancellation cannot interrupt cleanup. Every locked mutation is
        # synchronous on that loop, so release cannot interleave with one.
        if self._tag_loop is not asyncio.get_running_loop():
            raise _TagLoopError("Tagged backend belongs to another event loop")
        self._tag_tickets.discard(ticket)

    def _register_tags(self, key: str, tags: Tuple[str, ...]) -> None:
        self._tags_by_key[key] = tags
        namespace = key.rsplit(":", 1)[0]
        for tag in tags:
            self._keys_by_tag.setdefault((namespace, tag), set()).add(key)

    async def _tag_store(self, ticket: _TagTicket, value: bytes, expire: int) -> bool:
        self._bind_tag_loop()
        cap = self._require_tag_capacity()
        if type(expire) is not int or expire <= 0:
            raise ValueError("Tags require a positive integer TTL")
        async with self._operation():
            if ticket not in self._tag_tickets or not ticket.valid:
                return False
            key = ticket.key
            now = self._now
            victim = self._capacity_victim(key, now)
            if (
                key not in self._tags_by_key
                and len(self._tags_by_key) >= cap
                and (victim is None or victim not in self._tags_by_key)
            ):
                return False
            # A normal capacity eviction of an indexed victim frees a
            # membership slot. Never choose a second or different victim
            # just to make room in the metadata budget.
            try:
                self._set_locked(key, value, expire, now, victim)
                self._register_tags(key, ticket.tags)
            except BaseException:
                # Registration is not transactional on allocation failure.
                # Remove any partially registered value before releasing lock.
                self._discard(key)
                raise
            return True

    async def _tag_invalidate(
        self, scope: str, namespace: str, tags: Tuple[str, ...]
    ) -> int:
        self._bind_tag_loop()
        if namespace.rsplit(":", 1)[0] != scope or not 1 <= len(tags) <= 8:
            raise ValueError("Invalid tag invalidation boundary")
        async with self._operation():
            for ticket in self._tag_tickets:
                if ticket.scope == scope:
                    ticket.valid = False
            keys: Set[str] = set()
            for tag in tags:
                keys.update(self._keys_by_tag.get((namespace, tag), ()))
            now = self._now
            count = 0
            for key in keys:
                value = self._store[key]
                if value.ttl_ts is not None and value.ttl_ts > now:
                    count += 1
                self._discard(key)
            return count

    def _fence_clear(self, namespace: Optional[str], key: Optional[str]) -> None:
        for ticket in self._tag_tickets:
            scope = ticket.scope
            if namespace:
                if (
                    namespace == scope
                    or namespace.startswith(scope + ":")
                    or scope.startswith(namespace + ":")
                ):
                    ticket.valid = False
            elif key and key.startswith(scope + ":"):
                ticket.valid = False
            elif not key:
                ticket.valid = False

    async def clear(self, namespace: Optional[str] = None, key: Optional[str] = None) -> int:
        count = 0
        async with self._operation():
            self._fence_clear(namespace, key)
            if namespace:
                boundary = namespace + ":"
                keys = list(self._store.keys())
                for cache_key in keys:
                    if cache_key.startswith(boundary):
                        self._discard(cache_key)
                        count += 1
            elif key:
                if key in self._store:
                    self._discard(key)
                    count += 1
        return count
