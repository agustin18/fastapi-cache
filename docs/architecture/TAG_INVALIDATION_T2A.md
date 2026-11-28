# T2a — accepted bounded standalone Redis tag protocol

**Accepted for implementation in #166 (fb9179c); T2b and V1b are merged;
not released.**
Refs #97, #95, #53, #100, #111, #112, #102. Base 7747f4b (T1b #165 merged).
T2b requires independent code review and real Redis evidence.
Published 0.8.0 and existing Redis behavior remain unchanged. V1a local
installed evidence merged in #167 (1c660df); V1b merged #170 (856443f).
0.9.0 staging is prepared. If the invariants cannot be proved, defer Redis
tags explicitly rather than weakening T0 or publishing a distributed guarantee.

## Admission and deployment boundary

Propose keyword-only `RedisBackend(redis, enable_tags=False)` (name open
to review). Default false preserves existing command paths/key bytes and
supports the existing published client range. True permits the existing
app-scope decorator/handle tag API on exact standalone Redis only, not
Cluster, Sentinel, replica, HA, custom clients, legacy singleton tagged
routes or arbitrary external writers. Initial server qualification: Redis
7.4.x, primary, binary responses, noeviction, stable database and server
identity. No new mandatory dependency. Qualify client versions separately
from existing ordinary Redis support; 5.2.1 is the first target (available
on supported Python). Expand only with actual client-matrix proof. Reject unsupported local
client types, versions and settings before network I/O. Read-only
server-side checks at explicit first-use validation (INFO and CONFIG GET
maxmemory-policy) determine server eligibility before any tagged mutation;
denied/mismatched configuration fails closed. Recheck on reconnect; changing policy or
topology while serving is unsupported. A check is not protection against
a privileged administrator racing commands.

Require one application-managed Redis database with reserved metadata
root and reserved app key envelope; all adapters that mutate these keys
must run the compatible protocol with enable_tags=True. Raw clients, older
writers, replication restoration, FLUSHDB, manual metadata edits, and
mixed versions within this database are outside the coherence contract.
Operators must drain all writers and use a fresh database or rotate
scope/namespace and remove tagged metadata offline before rollback. Ordinary
untagged keys remain byte-for-byte unchanged. No cross-database coherence,
automatic tenant detection, or ownership of borrowed connections.

## Proposed hard limits (per Redis database, shared across processes)

| Dimension | Initial maximum |
|---|---:|
| Indexed tagged values | 4,096 |
| Memberships | 32,768 (8 per entry) |
| Live/in-flight tickets including invalidated debt | 1,024 |
| Tag TTL | 3,600 s |
| Ticket lifetime | 120 s |
| Encoded payload per value | 256 KiB |
| Aggregate indexed payload bytes | 64 MiB |
| Opportunistic expired-entry/ticket cleanup | 64 each per mutation |
| Clear scan deletion batch | existing 500, subject to measurement |

Counts include expired/unobserved debt until reclaimed. Budget is global,
not per arbitrary namespace/scope/client. No eviction of unrelated values
to free metadata. Reject oversized TTL at route configuration; oversize
payload, full index, or ticket exhaustion bypasses without storing and
uses T1b no-store/no-validator behavior. Reaching the ticket deadline is
a fenced-out write; never rerun an endpoint. No persistent per-tag
generation keys. Limits bound cardinality and payload bytes, not exact
RSS (Redis allocator and key overhead); measure actual memory separately.
No hot-path full database scan. Invalidation work bounded by admitted
memberships and tickets; qualify worst-case script time before approval.

## Representation (one fixed family per selected database)

Root `__fastapi_cache_tags_v1__`, separate from physical app keys:
- control HASH: schema, random 128-bit incarnation, health (ready/dirty),
  exact counters, common absolute metadata expiry deadline; fixed fields.
- entries HASH: physical key -> strict bounded record (scope prefix,
  namespace digest, sorted tags, absolute expiry, payload length, random
  per-write nonce). Expiry ZSET: physical key -> absolute server ms.
- reverse ZSET: score zero; lexicographic member namespace-prefix +
  delimiter + tag + delimiter + physical key. Canonical ASCII fields and
  fixed length digests make ranges unambiguous. No buckets keyed by tags.
- tickets HASH: random token -> scope, physical key, canonical tags,
  incarnation and expiry. Ticket-expiry ZSET and scope-ticket lex ZSET
  (score zero) permit bounded cleanup and exact scope fencing.
Each data structure has a reserved, non-user sentinel with the current
incarnation; cardinality checks exclude sentinels. No independent metadata
keys per request, scope, or tag. All names/version/fields are fixed or
strictly bounded. Redis script input validates grammar, count, maximum
length, exact types, sentinel identity and relevant record relationships
before writes. No user callback in script.

Keep four-field physical app key envelope and exact T1b domain-separated
digest. Tagged physical Redis string stores versioned binary header +
random nonce + encoded bytes, with absolute expiry. The corresponding
entry record contains the nonce, length and deadline. Tagged read must
verify record, exact tag-set, reverse memberships, string type, header,
nonce, length and positive remaining TTL before returning payload bytes.
Ordinary untagged values retain their exact bytes. Reserved tagged physical
payload format is internal; T2b must ensure raw get/get_with_ttl on
opted-in adapter decode only verified tagged values or miss, and do not
interpret ordinary untagged data as tagged. Unsupported out-of-band raw
replacement cannot accidentally be read as valid tagged bytes; a hostile
database writer able to forge all metadata is out of scope.

Use Redis TIME inside scripts, integer milliseconds (range validated),
PXAT/PEXPIREAT. At the exact deadline a value/ticket is expired; returned
HTTP TTL rounds down, and a positive subsecond value should bypass hit
rather than generate misleading freshness. Live invalidation count uses
positive server-ms remaining time, not rounded HTTP seconds. Common family
expiry is at least the maximum admitted value/ticket deadline plus a
120-second grace, renewed only as necessary under the mutation protocol.
At idle all metadata expires within the bounded horizon (max 3,720 s
from last admission/registration); payloads expire first. Old tickets
cannot register after root loss/recreation (incarnation/token mismatch).
If all family keys are absent, bootstrap a new random incarnation;
partial absence/wrong type/sentinel mismatch/counter mismatch is
integrity failure, not empty success. No background sweeper requirement.
Use bounded expiry cleanup on mutations; invalidation reconciles its
matched entries even if expired. An idle failure can leave fixed
orphan metadata keys if expiry itself failed; require explicit repair,
not a claim of automatic healing under arbitrary script errors.

## Linearization and failure protocol

One server-side EVAL per tagged lookup/admission, conditional store,
invalidation, raw exact mutation or bounded clear batch; no independent
GET/SET/SADD sequences. Prefer EVAL with bounded source (no NOSCRIPT retry
or dynamic Lua source); scripts are reviewed and unit-tested individually.
No automatic retry after sending a mutating command, including redis-py
connection-level retries; audit actual client code/version and fault-test
wire command counts. If the borrowed configuration cannot guarantee this,
reject it or use a separately reviewed single-attempt connection path
with correct disconnect-on-cancel, pool release and no borrowed-client
close. Do not mutate retry settings globally. Network error/cancellation
after dispatch has unknown commit, even if local task was cancelled;
explicit invalidation/clear errors propagate. Decorator read failure
obeys strict_read; read failure without a ticket computes uncached and
write uncertainty returns no-store/private without generated freshness.
No automatic re-execution, retry or fabricated count.

Redis scripts serialize execution but do not roll back runtime errors.
Every mutating script:
1. Validate arguments and preflight touched keys, types, sentinels, counts,
   exact affected records and membership links; calculate plan with bounded
   reads, no writes. Unknown/inconsistent state errors, never fabricate hits.
2. Set control health dirty before the first other mutation. Bootstrap
   writes dirty control with a bounded deadline before any other state.
   If the marker cannot be set, do not mutate anything else.
3. Extend the dirty control deadline to cover every planned value/ticket
   deadline plus grace before any new payload or ticket exists. Establish
   the common deadline on all family structures (including new keys)
   before publishing a new payload. Never shorten deadlines mid-script.
   If extension fails, leave dirty and do not publish the new payload.
   Apply planned removals/registrations and update counters. Write payload
   only after its record/index and deadlines are ready (or delete old
   payload before changing old membership). Never clear dirty before all
   relevant postconditions hold. A dirty marker must not expire before
   any payload or ticket potentially published by the failed mutation.
4. Set ready last. A failed script leaves dirty, so tagged operations
   reject/bypass and explicit invalidation/clear raises; no silent read of
   partially registered values. If marker exists but other family keys
   are missing, refuse bootstrap. Do not clear marker in a catch/finally.

The dirty marker protects tagged readers even if an unexpected OOM or
wrong-type error interrupts mutation. This may disable all tags in the
database until operator recovery; it is an intentional availability
tradeoff. Preflight errors before dirty have no partial effects.
No claim that this protocol survives arbitrary external deletion of both
control and other metadata, Redis crash restore, or admin writes; all
family loss cannot resurrect a valid ticket and all orphan tagged payloads
are misses. T2b must fault-inject at every mutation stage, including
initialization, expiry update and final health write, plus real noeviction
OOM and metadata loss. Reject release if any dirty/partial state permits
a tagged hit or fabricated successful invalidation. Operational recovery:
stop/drain all workers, inspect state, rotate to fresh database, remove
old reserved keys explicitly offline; no automatic FLUSHDB or repair.

## Operations

Lookup: verify metadata and hit conditions; no-cache deliberately admits
a refresh writer. On miss, purge bounded expired debt, admit a random
token only if below ticket cap. A ticket is bound to exact physical key,
tag-set, scope, incarnation, deadline. No scope epoch history. On HIT
no ticket. Release is best-effort explicit single-attempt script, and
bounded server expiry is authoritative (no leaked unbounded metadata on
cancel/network failure). Integration must release before handle lease
when possible without masking endpoint errors or changing cancellation;
unlike synchronous T1 release, Redis cleanup may fail, so document and
test its bounded debt.

Conditional store: verify live exact ticket and incarnation, and consume
ticket on successful registration. If absent/expired/fenced, return
false without storing. Replace old membership atomically, account exact
byte/count delta, reject over budget before mutation of value. A
different tag-set has a different key. No ticket reuse. Concurrent valid
writers may overwrite in serialized order. Store failure never exposes a
readable unindexed value. Remove empty reverse ranges naturally.

Invalidate: collect exact scope/namespace/tag lex ranges, deduplicate
keys, preflight all matched records, capture one server time, delete
payloads and all associated reverse/expiry records; count each verified
live value once. Remove all tickets for the scope using bounded scope
range (including sibling namespaces); no deletion of sibling values.
No active tickets means no persistent generation history. If record exists
but payload missing/expired, count zero and clean record; malformed live
payload/record mismatch is integrity error, not silently successful zero.
On a successful response no pre-invalidation ticket can publish.

Clear: exact scoped key deletion fences all tickets in that scope even
if key absent, detaches any membership, preserves existing physical
delete count. Namespace/app clear fences scope before legacy escaped
SCAN, then each bounded batch atomically detaches records and deletes
payloads under the same protocol. Namespace matching remains literal;
scope fences may conservatively include sibling namespaces but deletion
must not. A raw broader prefix may fence all tickets, never broaden
deletion. Direct no-argument clear remains a payload no-op, fences all
tickets when opted in. No metadata-root deletion by raw clear; reject
prefixes/keys that explicitly target the reserved metadata family.
Ordinary SCAN clear is not an atomic snapshot: new post-fence writers
may survive, or be removed by a later batch. On scan failure or
cancellation, effects partial, exception propagates. A successful clear
must not allow pre-fence writers to resurrect. Raw set on app physical
key atomically removes indexed membership before ordinary write; raw
ordinary keys stay on original path. Clear and overwrite count/TTL and
raw read behavior are compatibility tests, not assumptions.

## Gates before implementation approval and V1b

- Independent design review: API opt-in, eligibility/client matrix,
  common root lifetime, global budgets, dirty ordering, raw get/set/clear,
  cancellation/retry contract, rollback and repair. No code until accepted.
- T2b tests on real standalone Redis 7.4, two independent connections
  and processes, deterministic barriers: MISS/invalidate/store, empty
  invalidation, refresh, exact/namespace/app/raw clear, namespace and
  scope boundaries, concurrent writes and post-fence admission. Validate
  exact TTL edge, cleanup after idle, 1,024 ticket saturation, expired
  debt, global count/byte/membership caps, no cross-DB/foreign deletion.
- Negative cases: partial family loss, wrong types, invalid sentinel,
  nonce/payload mismatch, expired ticket and ABA, OOM, script errors
  before/after dirty, disconnect/restart, cancellation at dispatch,
  unknown commit, no auto replay; unsupported maxmemory-policy, client
  retry, decode_responses, Cluster, replica and denied required config.
- Prove exact one-attempt network behavior on admitted client versions
  with a controlled loopback/fault proxy, not a mock-only claim.
- Installed wheel/sdist on Python 3.8–3.14, chosen Redis client versions
  and actual server; T1 plus K1/Vary/auth/Request, HTTP/failure paths and
  rollback. Measure worst-case bounded script latency/cardinality, memory
  and TTL churn; report real counts and raw samples, no hosted-runner
  performance budget or HA certification. #100 remains open.
- If limits, health marker, retry control or lifecycle cannot be qualified,
  explicitly revise scope/defer T2. No merge/publication authorization
  from this RFC. #97 remains open through release.
