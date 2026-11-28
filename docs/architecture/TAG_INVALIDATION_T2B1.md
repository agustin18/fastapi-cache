# T2b.1 — private Redis single-attempt transport

T2a was accepted and merged in #166 (fb9179c). V1a merged #167.
This first implementation slice deliberately has no RedisBackend API
or decorator integration. It is not Redis tag support or release signoff.

The admitted client is redis-py 5.2.1, exact Redis, ConnectionPool and
TCP Connection, binary UTF-8 strict RESP2, explicit positive finite
socket timeout (connect timeout may inherit it), fixed nonnegative DB,
no custom parser, encoder, credential provider or connect callback.
These are conservative initial eligibility refinements for audit; other
client versions/configurations remain valid for ordinary Redis use.
No global retry setting is modified. A transport pins its event loop
and server run_id; restart/identity change requires a new transport and
operator reconciliation. A client pool must not be reconfigured or closed
during use. TLS/HA and arbitrary out-of-band mutation remain unqualified.

The exact pinned client source:
https://redis.readthedocs.io/en/v5.2.1/_modules/redis/asyncio/connection.html

Acquire the concrete pool connection before awaiting ensure_connection.
Handshake/checkout may retry before dispatch. Verify actual connection and
read-only INFO server, INFO replication, CONFIG GET maxmemory-policy,
CLIENT INFO on that same connection on every call. Require Redis 7.4,
standalone primary, noeviction, exact DB, RESP2 and stable run_id.
Send a single EVAL using send_command(check_health=False) and read_response;
do not use Redis.execute_command or retry wrappers. The borrowed pool
remains open. On failure disconnect the leased connection without waiting
for peer shutdown and release it; if disconnect itself fails, quarantine
the exact connection (remove it from the pinned pool without reuse),
attempt socket abort, preserve original error and log sanitized failure.
No replay. Server errors, disconnect,
timeout and cancellation propagate. A lost response can mean committed.
Preflight cannot defend against a privileged administrator racing commands.
Per-operation qualification adds round trips; V1b must measure this cost.

Tests exercise actual RESP2 socket frames with retries configured on the
borrowed client and controlled loss of reply, timeout and cancellation.
Dedicated real Redis 7.4 jobs relay frames to a disposable loopback service
and verify committed INCR count == 1 before the next explicit command.
No database flush. Main CI retains original test environment then appends
coverage from the pinned synthetic wire suite; no diff-cover exclusion.
Dedicated transport qualification on Python 3.8, 3.12, 3.14, not complete
installed matrix yet. Results NOT RUN until exact-HEAD CI.

Next T2b.2: fixed Lua family, sentinels, dirty marker, bounded tickets,
conditional registration and invalidation, raw read/set/clear and
expiry/partial-state tests. T2b.3: app/decorator integration, async ticket
cleanup, real cross-process and failure evidence. V1b integrated
qualification follows. No Redis tag feature is exposed by this PR.
