# T2b — Redis tagged invalidation candidate (unpublished)

Refs #97, #95, #53, #100, #111, #112, #102. T2a accepted #166,
transport #168 merged at 383d081; Lua, backend, app and HTTP integration
merged #169 at c099d9d; V1b merged #170 at 856443f. 0.9.0 staging is prepared;
not released or release signoff.

Explicit RedisBackend(redis, enable_tags=True) uses the qualified private
transport; redis-py 5.2.1, Redis 7.4 standalone primary, RESP2 binary TCP,
finite socket timeout, noeviction and stable server/DB identity.
Default false preserves ordinary Redis behavior and client range.
App scope and positive TTL <= 3600 required for tagged routes.
No new mandatory dependency. Existing T1 local contract remains.

Fixed seven-key metadata family (control, entry/expiry/reverse, ticket/
expiry/scope), random incarnation and write nonce, common absolute expiry,
global budgets per T2a. One constant Lua program dispatches operations.
It preflights touched records and links, uses server TIME, dirty before
mutation, extends metadata expiry before new admission/publication,
writes payload only after index and removes dirty last. Script errors do
not roll back; dirty/partial family refuses tagged reads and mutations.
Release best-effort and server ticket expiry bounds abandoned debt. No
automatic repair, retry or endpoint re-execution. Operator must drain,
inspect and rotate to a fresh database on dirty failure.

Raw app-key reads unwrap verified indexed strings; orphan header strings
miss. To avoid ambiguity with orphan tagged bytes, the opt-in adapter
reserves the binary header prefix for app-envelope raw values (reject
raw set with this prefix; pre-existing matching ordinary values miss).
Ordinary keys outside the envelope stay on legacy get/set. This is an
explicit eligibility refinement for review, not a change to default
Redis. Opted-in namespace clear fences before literal SCAN and executes
bounded atomic batches; no-arg clear fences all tickets, payload no-op.
An expired unobserved record may remain until bounded cleanup; no hit
without complete record and membership. Scope fences don't delete sibling
values. Namespace scan batches preserve binary raw keys and enforce the literal
byte prefix inside Lua.
Mixed old/new writers and out-of-band changes to reserved storage are
unsupported. No HA, Cluster, TLS or replica claims.

CI exercises real Redis 7.4 from isolated DB15 using exact client, two
independent borrowed pools, HTTP barriers, OR counts, raw operations,
partial family, dirty injection, incarnation loss, ticket caps and
expiry. Dedicated workflow includes prior wire fault tests. No flush.
Main CI supplements existing coverage with exact pinned client.
The suite also drives the real 4,096-entry/32,768-membership and
64-MiB byte caps, noeviction OOM and HTTP cancellation. V1b covered
version rollback, installed Python lanes and descriptive performance. The
manual idle-horizon probe remains release evidence. Final Phase B, security
delta and registry authorization remain pending. Source tests additionally inject bootstrap/deadline failures, exercise
an independent child process and accelerate expiry of an empty family.
[V1b integrated qualification](TAG_INVALIDATION_V1B.md) is merged. Do not infer
release readiness from passing source tests or a green PR.
