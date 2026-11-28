# T1a — local tag index and fence primitives

Development only; implements the internal storage portion of accepted T0
(#161). No public tags decorator or handle method in this PR. T1b must
integrate validated static tags, physical-key identity, lifecycle and HTTP
policy before any API is approved. T2 remains separate.

The existing InMemory lock serializes lookup/admission, registration,
invalidation, ordinary clear, expiry and LRU. Reverse maps contain only
currently indexed physical keys; the scope is derived from the internal
four-field physical envelope. Each active miss has an identity token
with a validity flag. Invalidation marks all active tokens in the scope
invalid, including sibling namespaces, without deleting sibling values.
Clear fences matching scopes even with zero removals. Ticket count is
bounded at 1,024, including invalidated tickets until their owning request
releases them. Release is synchronous in finally on the owning event loop:
all lock-held mutations are synchronous, so cancellation cannot interrupt
release. Shared use across distinct event loops/threads is not qualified;
T1b must enforce the tagged-path loop ownership contract.

Registration enforces min(max_entries, 10,000) on the resulting index.
At the cap, insertion may proceed only when the single normal capacity
victim (expired first, otherwise LRU) is itself indexed and frees a slot.
Otherwise the write bypasses without mutation. No additional or different
victim may be selected to make metadata space; existing raw-key overwrites
cannot evict another entry. The victim and TTL are determined from the same
clock sample under the existing lock. Ordinary capacity behavior is unchanged. The private primitive also rejects empty or over-eight tag counts and
mismatched scope/namespace invalidation boundaries. T1b must validate
canonical syntax and uniqueness before any public admission. Raw overwrites remove membership;
tagged lookup cannot treat raw bytes as a valid hit. A registration failure
removes the partial value/membership before leaving the lock. Private
primitives assume canonical validated tags and physical keys; T1b must
not expose them directly. No Redis, dependency or version changes.

Tests cover OR/live counts, scope and namespace separation, expiry, LRU,
raw overwrite, exact/namespace/app clear, empty invalidation fencing,
fresh vs stale admission, caps, partial registration and cancellation.
CI results must be checked on exact HEAD; T1b and V1 still require
installed, HTTP, K1/Vary/auth and independent review evidence.
