# T0 — accepted tagged invalidation contract (0.9.0)

**ACCEPTED — merged #161 (`40036cb`); T1a #164 and T1b #165 merged in development.**
T2 requires separate [protocol review](TAG_INVALIDATION_T2A.md); nothing here is published.
Refs #97, #95, #53, #100, #111, #112. Base `c5e8229787e38564d718a0e193613daa2ece687b`.
Published 0.8.0 remains immutable. K1 (#159) and CI separation (#160)
are merged. This document does not introduce or approve a public API.

## API and scope

Propose keyword-only `tags: Optional[Sequence[str]] = None` on
`cache` and `await handle.invalidate_tags(*tags, namespace="") -> int`.
An omitted/empty tag sequence uses the exact previous path. Nonempty tags
require an active app-scoped handle (including explicit handle binding),
an exact built-in supported backend and positive finite integer TTL.
T1 supports only bounded InMemory (`max_entries` explicitly set);
T2 may add exact standalone Redis after independent proof. Reject unsupported
backends, legacy singleton, subclasses, Redis Cluster and unbounded local
storage; do not silently downgrade to a non-invalidatable cache.
No dynamic tag callable, tag discovery, wildcard, global flush or public
backend ABC expansion. No automatic tenant identity or auth detection.
Applications must still supply complete identity-aware cache keys or bypass.

Example (proposed, not released):

```python
@cache(scope="app", namespace="catalog", expire=120, tags=("products", "stock"))
async def list_products():
    ...

await handle.invalidate_tags("products", namespace="catalog")
```

Tags are static, exact ASCII lowercase literals matching
`[a-z0-9][a-z0-9_-]{0,63}`; 1–8 unique names per entry or invalidation call.
Reject strings passed as sequences, non-string values, duplicates, empty
invalidation, invalid namespace and excessive counts before backend I/O.
Sort tags for canonical equality. Tag matching is OR (union), not AND;
each removed live value counts once, expired values count zero. Namespace
is the exact app namespace (empty is literal default, never wildcard).
A handle lease covers each operation, including invalidation, and observes
the existing active/draining/closed/wrong-loop rules. Borrowed backend
ownership unchanged. Same configured scope_id and storage mean deliberate
sharing; different scope IDs/namespaces must not delete each other's data.

## Identity, migration and HTTP behavior

Keep the existing four-field physical envelope, scope prefix and namespace
digest. Derive a separate versioned logical key from the existing logical
key (including K1 and Vary when present) plus canonical tags before the
physical hash; do not expose raw tag values or keys in diagnostics. Use an
unambiguous encoding (length framing or canonical JSON + SHA-256).
Tagged and untagged routes, and different tag sets, must not read each
other's cached entries. Physical clear(key), clear(namespace) and app clear
still cover tagged values; old untagged keys remain byte-for-byte unchanged.
Enabling/disabling tags changes that route's key space: clear affected old
entries or rotate namespace on deploy/rollback, after draining old writers.
A namespace must not be reused by mixed old/new writers expecting coherent
tag invalidation; old releases cannot implement the new index contract.
No HTTP cache-policy changes for ordinary HIT/MISS/304; existing auth,
Vary, explicit Request, failure-policy and K1 guards run before tagged
lookup. Cache-invalidation does not revoke already delivered or intermediary
responses. On a fenced-out write return the freshly computed response
without library-generated freshness, ETag or 304, preserve application
headers and apply conservative no-store/private policy as appropriate.
Do not automatically re-execute the endpoint or retry the write.

## Linearization and failure contract

A tagged miss obtains a fence at lookup, before invoking application code.
Invalidate and clear must prevent a miss admitted before that operation
from registering a value afterward. A read that completed before
invalidation may still finish returning its response; no claim of revoking
in-flight reads. A lookup after successful invalidation must not return an
invalidated value (absent a new post-fence write). A later request is
responsible for data-source consistency; this is not a DB transaction.
Concurrent writers admitted on the same fence may overwrite as today.
Conservatively fence all in-flight tagged writes in the affected scope
(including other namespaces) rather than require per-tag generations.
No deletion of unrelated values. This intentionally trades extra misses
for bounded fence state. Define invalidation count at its linearization
point, not a count of requests or prior entries.

T1: take one existing backend lock for lookup/fence, write/register,
invalidate/clear and expiry/eviction. No await inside the mutation section.
Cancellation while awaiting lock has no effect; after mutation, caller
may have lost the result. Exceptions from explicit invalidate propagate;
no automatic retry or success masking. Tagged lookup failure may compute
uncached according to existing read policy but must never write without
a valid fence. A tagged write or registration failure must never leave a
readable unindexed entry. Existing strict/recover/conservative flags retain
their documented behavior; add explicit tests for any new bypass branch.

T2: require atomic single-server conditional registration/invalidation
and fence check, not independent SET/SADD/DEL commands. Redis network
timeout/cancellation/disconnect can leave commit unknown; expose failure,
never retry automatically and never report a fabricated count. Application
must retry/reconcile explicitly or rotate namespace after draining writes.
Lua scripts are atomic relative to other commands but **not rollback**
on runtime errors; preflight all touched types, bounds and arguments,
design safe ordering and prove negative failure cases. Do not ship Redis
tags if OOM/partial execution can produce readable unindexed entries.
Keep standalone clear semantics documented: ordinary SCAN clear is not
atomic. For tagged data require fence advance before scan or a separately
qualified atomic bounded clear; after successful clear, old admitted
writers cannot resurrect. Concurrent post-fence writes may survive
namespace clear as in current Redis contract. Exact invalidation remains
atomic within admitted limits. No HA/TLS/Cluster certification.

## Metadata, limits and design choice

Choose **bounded exact reverse indexes plus write fencing**, rather than
per-tag generation keys that grow with every distinct invalidation or
lazy versioned keys left behind until TTL. Index membership is separate
from payload; never count metadata as cached values.
T1 maps (scope, namespace, tag) -> physical keys and physical key ->
canonical tag membership, with no empty index buckets. Enforce both a
per-backend tagged-entry cap (at most max_entries, hard proposal 10,000)
and an 8-tags/entry cap (at most 80,000 memberships); no independent
per-tag history. Tagged writes that would exceed budget bypass without
mutation; never silently evict unrelated untagged values solely to make
metadata space. Bound invalidation by that cap; no full-store scan for
tag operations. Expiry heap and LRU use existing common discard hook;
overwrite, exact clear, namespace clear, expiry observation and eviction
remove reverse membership under the same lock. Expired but unobserved
entries occupy capacity until observed/reclaimed, never unbounded metadata.
Metadata lifetime is tied to the borrowed backend, not handle.
Use scope fence state only for active admitted misses; remove the state
when last ticket is released in finally (including cancellation and
errors). Use opaque identity/token or monotonic incarnation to avoid ABA
on re-creation. Bound active tickets independently (proposal 1,024 per
backend); at limit bypass before endpoint execution. Invalidation with
no active tickets need not create persistent state. Ordinary clear must
fence active tickets even when no matching stored keys exist. Direct backend
clear (including a broader literal prefix) must also fence affected scope
tickets; conservatively fencing all active tickets on ambiguous raw clears
is acceptable, but deletion remains limited to the original clear boundary.
Raw backend set replacing an indexed key removes its reverse membership;
tagged lookup must treat missing/mismatched membership as a miss even when
raw bytes exist. Application-owned raw writes to reserved physical keys are
unsupported; never allow such writes to be read as valid tagged entries.
Scope-wide fences must not make unrelated already-indexed values unreadable.
Tag lookup/writes must not call user callbacks under backend lock.

T2 design investigation: separate versioned metadata root, exact scope
and namespace digest, bounded membership/expiry index and reverse
membership. Need finite TTL for metadata even when expiry callback is
absent, and cleanup bounded independently of request count. Consider a
per-scope epoch with random incarnation and bounded lease lifetime; a
missing/expired/recreated epoch must invalidate all old tickets, never
reset to a reusable default. A persistent generation per arbitrary tag
or scope is not acceptable without explicit cardinality/lifecycle bounds.
Need explicit max tag TTL, capacity per namespace and total storage,
bounded cleanup batch, expired-entry reconciliation, Redis eviction
policy and metadata-loss detection; if these cannot be proved, defer
T2 rather than assert parity. T1 must not expose a Redis API until T2
passes installed tests. Redis tagged reads must verify membership/fence
integrity or bypass if metadata is missing/corrupt. Do not rely on
keyspace notifications, background sweeper availability or unbounded
SCAN on a hot path. Do not alter legacy Redis key bytes or clear behavior.

## Acceptance matrix before release

- Decoration/config negatives: no tags/empty unchanged, exact supported
  backend, valid syntax/count/namespace, unknown/experimental/cluster,
  positive expiry, wrong loop and stopped handle, no legacy fallback.
- InMemory deterministic clock: HIT/MISS, OR union and duplicate count,
  expired count zero, TTL boundary, overwrite with changed expiry, LRU,
  clear exact/namespace/app, unrelated scope/namespace, bounds and no
  empty buckets, repeated churn, no unbounded generation/ticket history.
- Deterministic barriers (not sleeps): miss→invalidate→late write,
  invalidate empty→late write, miss→clear→late write, simultaneous
  writers, disjoint namespaces, cancellation before lock/after admission,
  backend failures, endpoint/encode failure and drain. Verify no stale
  resurrected entry, no leaked ticket and no generated HTTP freshness.
- K1/Vary/auth/request/response/conditional HTTP regression; tagged vs
  untagged and distinct tag-set identity, rollback, exact golden legacy
  keys. No automatic identity safety; #53 stays open.
- T2 additionally real Redis 7.4 on independent clients/processes:
  registration/invalidate interleavings, TTL/index cleanup after idle,
  malformed metadata, OOM/eviction or unsupported policy, unknown commit,
  cancellation, bounded scripts, namespace clear and disconnect/restart.
- V1 installed wheel/sdist on supported CPython 3.8–3.14, Redis client
  bounds and real Redis, compare published 0.8.0 and candidate off/on;
  measure index cardinality, TTL/LRU churn and invalidation 10/100/1k/10k
  (where cap permits), memory including metadata and tail counts.
  #100 remains open; descriptive smoke is not a latency budget.

## Accepted review decision and remaining gates

The T0 review accepted API spelling, app-only bounded-local T1, OR semantics, live
counts, tag-set key isolation, scope-wide fence and explicit bounds for
runtime implementation. T1a and T1b are merged in development; T2 still requires independent design and implementation review. T2 remains contingent on a separately reviewed
Redis protocol for atomicity, expiry, memory, errors and rollback.
No claim that this accepted design is a release signoff. #97 stays open.
