# T1b — local public tag integration (unpublished candidate)

Refs #97, #95, #53, #100, #111, #112. Implements the accepted T0 local
contract and merged T1a; merged in #165 (7747f4b), unpublished. No Redis tags.

- `cache(tags=None)` and empty sequences preserve existing key bytes and
  behavior. Nonempty sequences are normalized once, exact lowercase ASCII
  literals, unique, at most eight. App scope or explicit active handle only.
  Exact bounded InMemory, positive integer effective TTL; explicit zero
  does not fall back to configuration. Reject unsupported configuration
  even when caching is disabled. No new backend ABC methods.
- `await handle.invalidate_tags("products", "stock", namespace="catalog")`
  is OR, live unique count, exact scope/namespace. Empty namespace is
  literal default, not a wildcard. Errors propagate; no retries.
- Tagged key digest composes the existing app-key SHA-256 digest (after
  K1 and Vary), canonical tags and versioned binary domain prefix.
  The outer hash never consumes raw application input. Hashing identifies
  cache entries, not passwords or secrets; low-entropy keys are not
  protected against guessing. Do not supply secret material as cache keys
  or treat a cache-key digest as a credential storage mechanism. A non-UTF-8 leading
  byte makes the tagged preimage disjoint from any valid legacy text
  preimage even with arbitrary custom builders. Physical envelope
  and namespace digest remain unchanged; SHA-256 collision resistance
  assumed. No changes to legacy key goldens or to public published docs.
- First tag operation permanently pins the bounded backend to the current
  event loop, including raw get/set/clear and other handles. Admission
  tracking under a thread mutex prevents binding while foreign operations
  are pending; mutex never held across await. An idle lock from earlier
  untagged use is replaced on first binding when there are no admitted
  operations or held lock. Sequential use of the same
  tagged backend from another loop is deliberately rejected even after
  handle drain. Create a new backend for another loop. Untagged bounded
  stores track admissions but do not pin; unbounded legacy path is unpinned.
  No cross-thread or cross-process tag coherence.
- Tagged miss or no-cache refresh has an identity ticket. ExitStack
  releases it synchronously before lease exit, even when endpoint, coder
  or cancellation interrupts processing. No ticket, fenced write or
  tagged write failure returns the computed result without generated
  freshness/ETag/304, with no-store/private as applicable. No re-execution
  or retry. Existing response bypass, auth, explicit Request and K1 rules
  remain; existing recover_json recomputes without writing. T1a fences
  direct clear() tickets even when the historic no-argument clear is a
  no-op for payloads. App handle clear remains scoped.
- No automatic tenant isolation. Identity-aware custom builders still
  required for authenticated opt-in. No revocation of in-flight responses
  or intermediary caches; rotate namespace or clear/drain on migration
  and rollback. T2 Redis protocol/implementation and V1 installed evidence
  remain separate gates. CI is not independent approval or publication.
