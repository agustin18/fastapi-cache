# Roadmap: what is next?

**0.8.0 is published.** [fastapi-cache-stable 0.8.0](reference/releases.md)
was released 2026-11-26 with opt-in app-scoped configuration/lifecycle, backend
contracts, failure policies and installed isolation evidence. The legacy
singleton default remains compatible. `stable` contains subsequent development
changes; merged source does not imply a published distribution. This page describes proposals, not
a shipping date, certification or approval to publish.

## 0.8.0 release status (2026-11-26)

0.8.0 ships opt-in `CacheConfig`/`CacheHandle`, backend contracts and
`CacheFailurePolicy`; existing singleton users keep the default. C4 evidence
is descriptive and #100 remains open; no performance certification is claimed.
The 25-job Phase B, TestPyPI/PyPI parity and provenance are recorded in the
[release evidence](reference/releases.md).

## Historical 0.7.1 release status (2026-11-24)

| Track | Verified state | Unfinished acceptance |
|---|---|---|
| [#100](https://github.com/agustin18/fastapi-cache/issues/100) performance | Descriptive installed-wheel harness and historical 0.5.0/0.6.0 comparison; no speedup or regression claim | Independent hardware, faults and regression budgets approved before using them; merged #128 (`f81e60b`) adds descriptive real loopback TCP/Uvicorn measurements |
| [#111](https://github.com/agustin18/fastapi-cache/issues/111) backend | Basic InMemory/Redis capability smoke exists; [#123](https://github.com/agustin18/fastapi-cache/pull/123) (`612e9d6`) ships exact InMemory TTL expiry in 0.7.0/0.7.1 | Explicit cross-backend contract, experimental-provider limitations, clock skew and ownership review |
| [#112](https://github.com/agustin18/fastapi-cache/issues/112) failures | [#124](https://github.com/agustin18/fastapi-cache/pull/124) (`4dc66ad`) ships decode-before-304 in 0.7.0/0.7.1; broad policy still proposed | Approved corruption/serialization/backend error policy, security tests and opt-in recovery decision |
| [#99](https://github.com/agustin18/fastapi-cache/issues/99) / [#103](https://github.com/agustin18/fastapi-cache/issues/103) architecture | New per-app/non-HTTP APIs **deferred beyond 0.7**; singleton remains | Design issues open; no claim of safe automatic app or tenant isolation |
| [#110](https://github.com/agustin18/fastapi-cache/issues/110) release | Final 0.7.1 tag, 20-job Phase B, TestPyPI/PyPI parity and hashes are recorded in [release evidence](reference/releases.md) | Preserve the exact-artifact, first-attempt, tag, hash and maintainer-authorization gates for each future release |

The observed Redis performance difference between historical 0.5.0 and 0.6.0
**changed sign across GitHub-hosted CI sessions**, so no speedup, regression
or threshold is inferred from that evidence. #100 remains open.

[Historical 0.7.0 execution plan and evidence boundaries](plan-0-7.md).

## Next priority: 0.9

The next track is [#97](https://github.com/agustin18/fastapi-cache/issues/97) tag invalidation and [#49](https://github.com/agustin18/fastapi-cache/issues/49) safe parameter filtering, with the remaining #53/#100/#111/#112 residual scopes kept explicit. K1 is merged in development ([#159](https://github.com/agustin18/fastapi-cache/pull/159)); the T0 tag contract is accepted ([#161](https://github.com/agustin18/fastapi-cache/pull/161)). T1a internal InMemory primitives are merged ([#164](https://github.com/agustin18/fastapi-cache/pull/164)); T1b public integration is merged in development ([#165](https://github.com/agustin18/fastapi-cache/pull/165)). The Redis protocol was accepted in [#166](https://github.com/agustin18/fastapi-cache/pull/166) and local installed evidence merged in [#167](https://github.com/agustin18/fastapi-cache/pull/167). The private transport ([#168](https://github.com/agustin18/fastapi-cache/pull/168)), standalone Redis tags implementation ([#169](https://github.com/agustin18/fastapi-cache/pull/169)) and integrated V1b qualification ([#170](https://github.com/agustin18/fastapi-cache/pull/170)) are merged in development. The 0.9.0 promotion records are prepared; final source freeze, Phase B and separate release authorization remain pending. Redis tags are not published. Neither K1 nor tags is published in 0.8.0. The experimental DynamoDB TTL fix ([#162](https://github.com/agustin18/fastapi-cache/pull/162)) is merged in development; no capability promotion.

[#51](https://github.com/agustin18/fastapi-cache/issues/51) is completed for standard CPython 3.14 in published 0.7.2. Final Phase B passed 25/25 jobs; see the [release evidence](reference/releases.md). Python 3.8–3.10 remain functional legacy targets; 3.11–3.14 are the security target. Free-threaded 3.14t and 3.15 are outside scope; Memcached and DynamoDB remain experimental. Each future release still requires fresh exact-artifact evidence and separate authorization.

## Candidate scope — not a commitment

| Target | Candidate features | Mandatory design or quality boundary |
|---|---|---|
| 0.8.0 (published 2026-11-26) | #99 app scope, #111 backend contracts, #112 failure policies and #53/#100 C4 evidence | Backward-compatible opt-in, explicit ownership, cancellation and no automatic tenant isolation |
| 0.9 (candidate, unpublished) | #97 tags and #49 safe filtering | Tenant-safe keys, bounded indexes, race/TTL tests and reviewed invalidation scope |
| Later, if justified | #98 bounded stale | Separate expiry, failure and cancellation contract; no stale-safety promise |
| 1.0 | Public API and support-policy maturity | Explicit ongoing maintenance commitment and independent review |

[#103](https://github.com/agustin18/fastapi-cache/issues/103) remains a separate
design discussion after 0.8. Advanced Redis HA/TLS/Sentinel/Cluster qualification
([#102](https://github.com/agustin18/fastapi-cache/issues/102)) is not a core
release candidate. Document unsupported configurations; consider a plugin or
separate integration only if justified and independently qualified. Existing
standalone Redis support is unchanged; no Cluster namespace-clear or HA claim.

FIPS (#55) and experimental-provider corrections (#45) remain separate
maintenance tracks, not automatic additions to 0.9. Local single-flight
(#96) and events (#50) follow accepted contracts; outreach (#88) is separate.

A *smaller*, evidence-backed next release is preferable to shipping unsafe
concurrency, observability or distributed behavior by a date.

The authoritative published [0.8.0 provenance](reference/releases.md),
[compatibility](reference/compatibility.md) and
[security/tenant limits](guides/privacy.md) are unchanged. Docs on `stable`
must describe only shipped behavior; future proposals must not be described
as already published.
