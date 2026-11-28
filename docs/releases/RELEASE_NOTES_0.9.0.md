# fastapi-cache-stable 0.9.0 — release notes (promotion candidate)

**Status:** promotion candidate, not published. The source version and release
records are prepared for review; no tag, TestPyPI or PyPI artifact is
authorized by this document.
The current published release remains [0.8.0](RELEASE_NOTES_0.8.0.md).

0.9.0 adds two opt-in caching features and one experimental-provider
correction. Existing imports, singleton initialization, default keys and
request behavior remain compatible for applications that do not opt in.

## User-visible changes

- **Safe parameter filtering:** `@cache(exclude_params=...)` can exclude
  explicitly declared, zero-argument service dependencies from the default
  key. The legacy path is unchanged when the option is omitted or empty.
  Only supported scalar values are encoded; unsupported values, auth/request
  contexts, custom builders and ambiguous dependency configurations bypass
  caching instead of being ignored. The option is not tenant detection and
  does not make arbitrary hidden context safe. See #49 and the K1 contract.
- **App-scoped tag invalidation:** `@cache(tags=...)` and
  `CacheHandle.invalidate_tags(...)` provide opt-in literal tags for bounded
  InMemory and standalone Redis app-scoped caching. Tags are normalized and
  bounded; InMemory keeps its local capacity and ticket semantics. Redis tags
  require the qualified `RedisBackend(..., enable_tags=True)` profile:
  redis-py 5.2.1, Redis 7.4 standalone, finite socket timeout and
  `noeviction`. The default Redis path and client range are unchanged.
- **Redis tag reliability:** the tagged Redis path uses one bounded Lua
  program, scope-wide write fencing, server-time deadlines, bounded metadata
  cleanup and a dirty failure marker. Ticket-backed missed reads avoid
  publishing unowned writes. The qualified profile covers the documented
  entry, membership, ticket and byte limits; expired metadata can remain
  until bounded cleanup. Invalidation is not a cache flush and does not
  delete unrelated keys.
- **Tagged HTTP responses:** app-scoped tagged routes use the existing
  app-key envelope, K1 filtering, Vary and authorization boundaries. A failed
  tagged read or write returns an uncached response without a freshness
  validator rather than serving an unverifiable cache record.
- **Experimental DynamoDB correction:** direct reads now honor TTL, including
  explicit nonpositive TTL as an expired entry. DynamoDB remains experimental;
  `clear` is still unsupported and no real-service parity claim is made.
- **Integrated V1b evidence:** installed wheel/sdist tests cover CPython
  3.8–3.14, real Redis 7.4.12, the qualified Redis client, selected regression
  suites, cross-version rollback and descriptive performance against the
  published 0.8.0 baseline. Tag and transport suites require zero skips.

## Explicitly not added

No automatic tenant/identity isolation, Redis Cluster, Sentinel, TLS,
replication/HA behavior, global flush, unbounded tag cleanup, retry/repair of
a dirty family, single-flight, cache events, stale serving or owned backend
transfer. Tag invalidation does not revoke responses already in flight or
held by an intermediary. Custom/experimental adapters remain outside the
qualified tag contract. Pickle still requires fully trusted storage.

## Compatibility

Python metadata remains `>=3.8,<3.15`; Python 3.8–3.10 are functional legacy
profiles and 3.11–3.14 are the security target. The default key format,
legacy singleton behavior and existing backend signatures are unchanged.
The new tag and filtering paths are opt-in and use versioned, domain-separated
key material. Existing cached entries are not migrated automatically; rotate
the namespace or clear the relevant old entries when changing filtering or tag
semantics. Redis tag mode deliberately requires the exact qualified client
profile and an app-scoped handle.

## Security and operational boundaries

`#53` remains open: neither filtering nor tags automatically discovers tenant,
authorization, locale or arbitrary request context. Use a validated
identity-aware key builder and explicit bypass where appropriate. `#97` and
`#49` remain open through publication for their documented residual limits.
`#100` performance evidence is descriptive, not a latency or no-regression
certification. `#102` advanced Redis profiles remain out of scope, `#45`
remains experimental, and `#111`/`#112` keep their broader residual scopes.
An ETag is not data integrity or authorization.

## Evidence and publication state

V1b installed, rollback and descriptive performance evidence is recorded in
the V1b workflow artifacts and [TAG_INVALIDATION_V1B.md](../architecture/TAG_INVALIDATION_V1B.md).
The actual maximum idle-horizon probe requires more than 3,700 seconds of real
time and is available only through manual `workflow_dispatch`; it is not a PR
gate. Final source SHA, Phase B, fresh security delta, exact artifact hashes,
TestPyPI/PyPI and provenance remain separate release gates. This staging
record does not authorize a tag or registry upload.
