# ChangeLog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

This project uses [*towncrier*](https://towncrier.readthedocs.io/) and the changes for the upcoming release can be found in <https://github.com/agustin18/fastapi-cache/tree/stable/changelog.d/>.

<!-- towncrier release notes start -->

## [0.9.0](https://github.com/agustin18/fastapi-cache/tree/v0.9.0) - 2026-11-28

### Features

- Add opt-in default-key filtering limited to explicit service dependencies, versioned scalar keys and conservative bypass for unsupported contexts. [#49](https://github.com/agustin18/fastapi-cache/issues/49)
- Add opt-in app-scoped literal tags and scoped invalidation for bounded InMemory; Redis tags remain unsupported pending separate qualification. [#97](https://github.com/agustin18/fastapi-cache/issues/97)
- Add explicitly opted-in standalone Redis tag invalidation for the qualified Redis 7.4/redis-py 5.2.1 profile. [#169](https://github.com/agustin18/fastapi-cache/issues/169)

### Bugfixes

- Fix experimental DynamoDB direct reads returning expired values, and preserve explicit nonpositive TTL as an expired entry rather than treating zero as persistent. [#45](https://github.com/agustin18/fastapi-cache/issues/45)

### Improved Documentation

- Document the published 0.8.0 release, opt-in app scope, backend contracts and failure policies. [#156](https://github.com/agustin18/fastapi-cache/issues/156)
- Record the post-release 0.8.0 documentation deployment in the final provenance. [#157](https://github.com/agustin18/fastapi-cache/issues/157)

### Misc

- Introduce private bounded InMemory tag-index and write-fencing primitives; public tag integration remains pending. [#97](https://github.com/agustin18/fastapi-cache/issues/97)
- Separate C4 installed isolation from descriptive performance; use a reduced PR smoke and manually dispatch the full balanced experiment against pinned published baselines. [#160](https://github.com/agustin18/fastapi-cache/issues/160)
- Add installed local tag qualification and descriptive benchmarks against the published 0.8.0 baseline. [#167](https://github.com/agustin18/fastapi-cache/issues/167)
- Add private single-attempt transport qualification for future standalone Redis tag invalidation; Redis tags are not enabled. [#168](https://github.com/agustin18/fastapi-cache/issues/168)
- Qualify integrated local and Redis tagged cache behavior with installed artifacts, cross-version rollback, real idle expiration and descriptive performance evidence. [#170](https://github.com/agustin18/fastapi-cache/issues/170)

## [0.8.0](https://github.com/agustin18/fastapi-cache/tree/v0.8.0) - 2026-11-26

### Features

- Add opt-in HTTP application-scoped cache configuration and borrowed lifecycle handles for InMemory and standalone Redis, preserving the legacy singleton default. [#99](https://github.com/agustin18/fastapi-cache/issues/99)
- Codify built-in backend capabilities and app-scope admission without changing legacy backend signatures, TTL semantics or ownership. [#111](https://github.com/agustin18/fastapi-cache/issues/111)
- Add opt-in app-scoped cache failure policies for classified Redis read errors, conservative failed-write responses and uncached recovery from built-in JSON syntax errors. [#112](https://github.com/agustin18/fastapi-cache/issues/112)

### Misc

- Add installed-artifact application isolation and privacy evidence and a reproducible descriptive comparison against published 0.7.2; no performance certification. [#100](https://github.com/agustin18/fastapi-cache/issues/100)

## [0.7.2](https://github.com/agustin18/fastapi-cache/tree/v0.7.2) - 2026-11-25

### Improved Documentation

- Stage standard CPython 3.14 compatibility, extending the Python and Redis metadata ranges and exact-artifact release validation while preserving the legacy functional profiles. Publication remains separately gated. [#51](https://github.com/agustin18/fastapi-cache/issues/51)

### Misc

- Add an experimental CPython 3.14 qualification workflow with isolated diagnostic metadata, real Redis 7.4, installed consumer probes and runtime security evidence. This does not expand published Python support. [#51](https://github.com/agustin18/fastapi-cache/issues/51)

## [0.7.1](https://github.com/agustin18/fastapi-cache/tree/v0.7.1) - 2026-11-24

### Improved Documentation

- Rebuild the published package metadata from the corrected README so the PyPI long description no longer advertises 0.6.0. No runtime code, import or API changes; 0.7.0 remains a separate immutable artifact.

## [0.7.0](https://github.com/agustin18/fastapi-cache/tree/v0.7.0) - 2026-11-24

### Bugfixes

- Make RedisBackend.get_with_ttl return the documented (TTL, bytes-or-None) tuple rather than forwarding redis-py's pipeline list; preserve Redis TTL sentinels and the cache value without changing key formats. [#111](https://github.com/agustin18/fastapi-cache/issues/111)

### Improved Documentation

- Use the published package version as the validation authority for the navigable docs and manual Pages checks, refresh the public roadmap and hosting runbook, and repin the isolated published-before/after migration demonstration to 0.6.0 without deploying a website. [#48](https://github.com/agustin18/fastapi-cache/issues/48)
- Correct the published 0.6.0 documentation archive and add a dedicated 0.7.0 execution and issue-alignment page. [#115](https://github.com/agustin18/fastapi-cache/issues/115)
- Publish the Zensical documentation site from stable through GitHub Pages, with a read-only build, restricted deploy job, link and current-release checks, automatic documentation deployment, improved backend navigation and edit links. [#116](https://github.com/agustin18/fastapi-cache/issues/116)
- Record the live GitHub Pages documentation URL, update the hosting guide and package documentation metadata, and add the PyPI social link. [#117](https://github.com/agustin18/fastapi-cache/issues/117)
- Record the live GitHub Pages deployment in the roadmap and 0.7.0 execution plan, and keep immutable version routes as the remaining documentation follow-up. [#118](https://github.com/agustin18/fastapi-cache/issues/118)
- Render Material and other icon shortcodes in the documentation site, and fail docs CI if raw icon shortcodes leak into built HTML. [#119](https://github.com/agustin18/fastapi-cache/issues/119)
- Put the documentation link at the top of the README and add the Python compatibility badge; the repository home page now points to the live documentation site. [#127](https://github.com/agustin18/fastapi-cache/issues/127)
- Align unreleased 0.7.0 roadmap and public guidance after merging scoped InMemory TTL and cache-HIT conditional 304 fixes, while preserving the published 0.6.0 contract and deferred app/non-HTTP API decisions. [#129](https://github.com/agustin18/fastapi-cache/issues/129)
- Prepare a narrow 0.7.0 scope and pre-audit decision packet, clarify missing evidence versus release authorization, and distinguish pre-tag independent review from post-tag verification. [#134](https://github.com/agustin18/fastapi-cache/issues/134)
- Document proposed proportionate 0.7.0 release gates, risk decisions and honest draft notes without approving tag or registry promotion. [#135](https://github.com/agustin18/fastapi-cache/issues/135)

### Misc

- Add a published 0.6.0 wheel SHA-verified real loopback TCP/Uvicorn HTTP performance profile with InMemory and standalone Redis, correctness checks, raw timings and provenance; independent hardware and regression budgets remain out of scope. [#100](https://github.com/agustin18/fastapi-cache/issues/100)
- Make the immutable Phase B and both publish workflows derive release version and artifact identity from package metadata; preserve fail-closed source, job, attempt, hash and TestPyPI checks, with a no-upload 0.7.0 synthetic dry-run. [#110](https://github.com/agustin18/fastapi-cache/issues/110)
- Introduce a test-only shared InMemory/standalone Redis backend contract smoke suite and an explicit capability RFC for TTL, selective clearing and experimental backend limitations; no backend implementation change. [#111](https://github.com/agustin18/fastapi-cache/issues/111)
- Validate cached data before returning a conditional 304 on a cache HIT, preventing corrupt cache bytes from satisfying an HTTP validator; no general error recovery policy change. [#112](https://github.com/agustin18/fastapi-cache/issues/112)
- Extend the published 0.6.0 performance harness with bounded full-profile repetitions, process and Redis resource evidence, aggregate variance reporting and complete temporary HTTP namespace cleanup; no runtime change. [#121](https://github.com/agustin18/fastapi-cache/issues/121)
- Add isolated SHA-256-verified historical 0.5.0 versus 0.6.0 installed-wheel comparison with balanced AB/BA runs on common InMemory, HTTP and standalone Redis workloads; report descriptive paired ratios only. [#122](https://github.com/agustin18/fastapi-cache/issues/122)
- Expire InMemory entries at their integer-second TTL deadline (inclusive) for both bounded and unbounded storage, with deterministic clock and heap-reclamation regressions; no changes to published 0.6.0 artifacts. [#123](https://github.com/agustin18/fastapi-cache/issues/123)
- Update published 0.6.0 compatibility and proposed 0.7.0 release documentation, including architecture RFCs, independent counteraudit handoff and performance pre-registration protocol. [#125](https://github.com/agustin18/fastapi-cache/issues/125)
- Distinguish the unpublished 0.7.0 development wheel from the immutable 0.6.0 published distribution, while retaining fail-closed final release identity checks and version-correct public documentation. [#130](https://github.com/agustin18/fastapi-cache/issues/130)
- Expand cross-backend conformance and characterize cache error/cancellation paths without adopting a new recovery policy or claiming real Redis outage resilience. [#131](https://github.com/agustin18/fastapi-cache/issues/131)
- Permit SHA-verified local candidate wheel measurements with the existing loopback HTTP socket harness without changing the immutable 0.6.0 published baseline or claiming performance qualification. [#132](https://github.com/agustin18/fastapi-cache/issues/132)
- Add disposable installed-wheel Redis 7.4 real daemon stop/restart, concurrent failure and recovery qualification without changing backend error policy or claiming HA. [#133](https://github.com/agustin18/fastapi-cache/issues/133)

## [0.6.0](https://github.com/agustin18/fastapi-cache/tree/v0.6.0) - 2026-11-21

### Features

- Add an optional `InMemoryBackend(max_entries=...)` capacity limit with per-instance least-recently-used eviction, expired-entry cleanup before eviction, and no behavior change when omitted. The bound counts entries rather than payload bytes and does not synchronize separate worker processes. [#54](https://github.com/agustin18/fastapi-cache/issues/54)

### Bugfixes

- Inspect every Authorization and Cookie field occurrence before applying credential-aware caching policy. For cached HTTP results on authenticated-caching opt-in routes, keep intermediary caching private and disabled with `Cache-Control: private, no-store`, while retaining explicitly keyed server-side caching and existing default key compatibility. [#53](https://github.com/agustin18/fastapi-cache/issues/53)
- Require a complete first-attempt release evidence job matrix, reject incomplete or mismatched TestPyPI distributions, and bind migration lanes to the exact workflow run and attempt. [#92](https://github.com/agustin18/fastapi-cache/issues/92)

### Improved Documentation

- Create a searchable, responsive docs site with separate beginner installation and safe fastapi-cache2 migration, explicit 0.5.0 security/capability boundaries, release evidence, and read-only CI previews. Update the published 0.5.0 quickstart and separate the completed 0.5.0 release from 0.6.0 planning. [#48](https://github.com/agustin18/fastapi-cache/issues/48)
- Replace the illustrative authenticated cache key builder with a route-specific structured key over verified identity and clarify the candidate HTTP privacy policy. [#53](https://github.com/agustin18/fastapi-cache/issues/53)
- Add an evidence-bound public API reference and comparative alternatives guide, plus an explicit manual GitHub Pages deployment workflow and documented 0.5.0/0.6.0 docs versioning plan; no website is automatically published. [#86](https://github.com/agustin18/fastapi-cache/issues/86)
- Add a cross-platform, isolated before/after migration demo for published fastapi-cache2 0.2.2 and fastapi-cache-stable 0.5.0, illustrating unchanged imports, ordinary cache hits, and intentional private-request safety differences. [#88](https://github.com/agustin18/fastapi-cache/issues/88)
- Define reproducible technical verification and maintainer approval as the release criteria, with no mandatory adopter count or external application validation. Welcome reproducible user feedback without making adoption a prerequisite for publishing or announcing a version. [#91](https://github.com/agustin18/fastapi-cache/issues/91)
- Update documentation after #85: describe the unreleased, opt-in, read-only entry-count InMemory limit separately from the published unbounded 0.5.0 API, with source-vs-artifact assertions and refreshed roadmap/release gates. [#92](https://github.com/agustin18/fastapi-cache/issues/92)

### Misc

- Bind installed-runtime security checks and both manual publication stages to the exact migration-tested wheel and sdist, verifying source SHA, run provenance, individual approved hashes and TestPyPI digest parity before production publication. [#92](https://github.com/agustin18/fastapi-cache/issues/92)
- Stage the 0.6.0 candidate's exact wheel/sdist migration-and-rollback verification, installed InMemory capacity probe, draft release notes and fail-closed evidence ledger. This prepares a release review without tagging or publishing packages. [#94](https://github.com/agustin18/fastapi-cache/issues/94)

## [0.5.0](https://github.com/agustin18/fastapi-cache/tree/v0.5.0) - 2026-11-21

### Features

- Add opt-in `@cache(vary_headers=...)` to isolate explicitly listed request-header variants using versioned hashed keys, while preserving the default key format and Request/authentication bypasses. [#53](https://github.com/agustin18/fastapi-cache/issues/53)

### Improved Documentation

- Add a reproducible isolated installation and security-audit matrix for bare, Redis-extra and source-distribution runtime profiles on supported modern Python versions. [#66](https://github.com/agustin18/fastapi-cache/issues/66)
- Add a reproducible PyPI-to-PyPI migration comparison with immutable default-key goldens, independent InMemory/Redis consumers, scoped cache cleanup, and rollback evidence for the published 0.2.2 to 0.4.1 transition. [#69](https://github.com/agustin18/fastapi-cache/issues/69)

### Misc

- Require a fresh authenticated Dependabot delta before production PyPI publication; fail closed on new high/critical risk, review-required changes or incomplete data without blocking TestPyPI. [#66](https://github.com/agustin18/fastapi-cache/issues/66)
- Add reproducible 0.5.0 candidate wheel/sdist migration-and-rollback verification across supported Python profiles, with exact commit/artifact hashes, an independent clean consumer and a separate manual release gate. [#69](https://github.com/agustin18/fastapi-cache/issues/69)

## [0.4.1](https://github.com/agustin18/fastapi-cache/tree/v0.4.1) - 2026-11-20

### Bugfixes

- Partition default cached HTTP entries for factory-generated handlers, including handlers wrapped with `functools.wraps` that capture values through default arguments without code free variables. Use stable method/Host/mount/path plus the legacy key; preserve ordinary unwrapped module-level keys, the exported key builder and custom builders. Existing generated/wrapped entries are intentionally not reused; Host casing is normalized and untrusted Host values require edge validation. HTTP InMemory/Redis isolation, namespace clearing and key compatibility are covered; hidden request context remains tracked in #53. [#68](https://github.com/agustin18/fastapi-cache/issues/68)

### Improved Documentation

- Make the Towncrier PR gate recognize Markdown/RST-only documentation updates while still requiring fragments for source, packaging, tests and workflows; add fail-closed regression coverage and the 0.5.0 release-train planning. [#67](https://github.com/agustin18/fastapi-cache/issues/67)

## [0.4.0](https://github.com/agustin18/fastapi-cache/tree/v0.4.0) - 2026-11-20

### Features

- Broaden the optional Redis client compatibility contract using Python-specific dependency markers: Python 3.8 admits redis-py 4.x through 6.1.x, Python 3.9 through 7.0.x, and Python 3.10–3.13 through 8.1.x. Keep redis-py 4.x migration paths valid, and require real-server, wheel/sdist, metadata, and consumer regressions. Redis Cluster namespace clearing, Sentinel/TLS transport certification, and arbitrary binary caching with `decode_responses=True` remain outside the supported scope. [#47](https://github.com/agustin18/fastapi-cache/issues/47)

### Changes

- Remove `uvicorn` from mandatory runtime dependencies; keep it only for examples/local development and retain `jinja2` for the eager `starlette.templating` import. [#44](https://github.com/agustin18/fastapi-cache/issues/44)

### Improved Documentation

- Add a read-only Dependabot delta mode with distinct blocking/incomplete/review exit codes and a manual/scheduled security workflow; it never rewrites snapshots or triage evidence. [#46](https://github.com/agustin18/fastapi-cache/issues/46)


## [0.3.1](https://github.com/agustin18/fastapi-cache/tree/v0.3.1) - 2026-11-19

### Bugfixes

- Conservatively bypass cache reads and writes when an endpoint explicitly declares `Request` and uses the default key builder: hidden request headers/state cannot otherwise be guaranteed to partition cached representations. Endpoints using a custom, identity-aware key builder can still cache. Legacy key formats and normal `Header(...)` argument caching remain unchanged. [#53](https://github.com/agustin18/fastapi-cache/issues/53)

### Improved Documentation

- Update post-0.3.0 publication status, release provenance, migration and support guidance; provide a tested-scope quickstart and a linked, prioritized 0.3.1/0.4.0 maintenance and compatibility roadmap. [#52](https://github.com/agustin18/fastapi-cache/issues/52)

## [0.3.0](https://github.com/agustin18/fastapi-cache/tree/v0.3.0) - 2026-11-19

### First stable release

- Promote the previously tested `0.3.0rc2` runtime to the first stable
  `fastapi-cache-stable` release. The Python module remains `fastapi_cache`
  and documented migration behavior is unchanged since RC2; see
  [the 0.3.0 release notes](docs/releases/RELEASE_NOTES_0.3.0.md) and
  [the migration guide](MIGRATION.md).
- Preserve Python 3.8–3.10 as **functional legacy compatibility only**;
  recommend server-side CPython 3.11–3.13 for best-effort security maintenance.
  Memcached/DynamoDB remain experimental; redis-py 4.x is the supported
  Redis client line in this release.

### Improved Documentation

- Record RC2 publication evidence, reconcile the captured Dependabot alerts
  with the security ledger and explicitly bound the remaining conditional
  legacy/consumer vulnerabilities without claiming they were globally
  fixed. [#40](https://github.com/agustin18/fastapi-cache/pull/40)
- Document legacy Python security limitations, recommended modern
  environments and shared-dependency risks, alongside a roadmap for
  post-0.3.0 development. [#41](https://github.com/agustin18/fastapi-cache/pull/41)

### Misc

- Prepare stable version metadata, release notes and the maintainer-directed,
  explicitly scoped acceptance of 21 previously reviewed open GHSA. This
  acceptance does not dismiss alerts, guarantee downstream application
  security or eliminate the need to verify the final published distribution.
  [#42](https://github.com/agustin18/fastapi-cache/pull/42)

## [0.3.0rc2](https://github.com/agustin18/fastapi-cache/tree/v0.3.0rc2) - 2026-11-19

### Bugfixes

- Add opt-in FastAPI return-annotation response-model inference with
  `@cache(infer_response_model=True)`, while preserving legacy route
  registration and cache-key behavior by default. Characterize injected
  dependency keys and strengthen optional pagination integration tests. [#33](https://github.com/agustin18/fastapi-cache/issues/33)
- Remove the unused Redis example static-file mount, which previously served the process working directory and exposed legacy Starlette FileResponse paths. Track the conditional Starlette Range-header GHSA for explicit pre-stable reconciliation without claiming downstream dependencies are patched. [#37](https://github.com/agustin18/fastapi-cache/issues/37)

### Improved Documentation

- Clarify migration, exact release-artifact validation and rollback precautions;
  document inherited integration limits, and correct README Redis lifecycle and
  custom key-builder examples. [#31](https://github.com/agustin18/fastapi-cache/issues/31)
- Move immutable Dependabot snapshots, the advisory triage register and the security dependency inventory into `audit/security/`, with links and reconciliation defaults updated. Keep existing user-facing guide URLs stable. [#36](https://github.com/agustin18/fastapi-cache/issues/36)

### Misc

- Refresh the Poetry dependency lock to reduce vulnerable, stale transitive packages while retaining the Python 3.8–3.13 compatibility contract. Security dispositions remain subject to profile-specific review. [#35](https://github.com/agustin18/fastapi-cache/issues/35)
- Capture and reconcile the authenticated Dependabot snapshot after PR #37. Document the Starlette Range-header GHSA as a conditional legacy/consumer risk for RC2 without marking the alert fixed or extending security support to Python 3.8/3.9. [#38](https://github.com/agustin18/fastapi-cache/issues/38)

## [0.3.0rc1](https://pypi.org/project/fastapi-cache-stable/0.3.0rc1/) - 2026-11-18

### Bugfixes

- Request `Cache-Control` directives are parsed case-insensitively across comma-separated and
  repeated header fields. `no-cache` recomputes and refreshes the wrapped endpoint result, while
  `no-store` bypasses the decorator cache for that request. [#26](https://github.com/agustin18/fastapi-cache/issues/26)

### Misc

- Stable `0.3.0` preserves installation on Python `>=3.8,<3.14`. Python 3.8–3.10 remain legacy
  functional-compatibility targets without a security-support commitment; the security-supported
  matrix is Python 3.11–3.13. Critical advisories in legacy profiles still require applicability
  triage before stable.

  The dependency lock selects Pendulum by Python version and includes time-machine only for the
  CPython 3.8 metadata requirement.

  JsonCoder preserves the instant and UTC offset of timezone-aware datetimes; the JSON format does
  not retain the original IANA timezone identifier. [#25](https://github.com/agustin18/fastapi-cache/issues/25)
- Add a guarded Redis migration E2E harness for the legacy writer, candidate reader, targeted
  namespace cleanup and rollback path. [#27](https://github.com/agustin18/fastapi-cache/issues/27)
- Scope the target stable `0.3.0` DynamoDB extra to Python `>=3.10` and
  `aiohttp>=3.14.4`; the extra is not installed on Python 3.8/3.9. Modern Poetry
  development profiles lock AnyIO to `>=4.14.2`. AnyIO 4.5.2 remains only in isolated
  Python 3.8/3.9 tests with no untrusted external endpoints; this does not extend the
  security-support commitment to consumer applications. [#28](https://github.com/agustin18/fastapi-cache/issues/28)

## [0.3.0b1](https://github.com/agustin18/fastapi-cache/tree/v0.3.0b1) - 2026-11-16

### Bugfixes

- `FastAPICache.init()` now raises `RuntimeError` when called a second time instead of
  silently keeping the first configuration. Call `FastAPICache.reset()` before
  re-initializing, or pass the keyword-only `force=True` to replace the current configuration
  explicitly. Applications that call `init()` from a lifespan handler must pass `force=True`
  or reset first, because the handler runs on every startup. The bundled examples do this.

  The decorator now resolves the coder and expiry per request instead of overwriting the
  values captured at decoration time, so a re-initialization also applies to endpoints that
  were already called. Reusing the same backend and namespace across coders can leave
  entries in an incompatible format; flush or rotate the namespace when the coder changes. [#18](https://github.com/agustin18/fastapi-cache/issues/18)

### Improved Documentation

- Add GitHub issue forms for bug reports and feature requests, with a template chooser that
  links to the support policy, migration guide, compatibility contract and private
  vulnerability reporting. Blank issues are disabled so reports arrive with the information
  needed to triage them.

  Enable GitHub Issues for the repository and point every bug-reporting reference at a real
  channel instead of "when issues are enabled". Security reports continue to use private
  vulnerability reporting, never a public issue. The security response targets are now stated
  as best-effort targets rather than contractual guarantees. [#20](https://github.com/agustin18/fastapi-cache/issues/20)

### Misc

- Remove the unused `tox.ini` and the `tox` development dependency. CI already runs the
  supported matrix through GitHub Actions, and `CONTRIBUTING.md` documents `pip`, `pytest`,
  Ruff and pre-commit instead of tox, so the tox file only declared a stale Python 3.7-3.11
  matrix that no longer matched reality.

  Add unit tests for the Memcached and DynamoDB backends using fake clients, and run them in a
  new `optional-backends` CI job. They cover key encoding, get/set, TTL handling and the
  unimplemented `clear`. Both backends remain Experimental: there are no integration tests
  against a real service, and `MemcachedBackend.get_with_ttl()` still returns a fixed `3600`
  instead of the real remaining time. [#19](https://github.com/agustin18/fastapi-cache/issues/19)

## [0.3.0a2](https://github.com/agustin18/fastapi-cache/tree/v0.3.0a2) - 2026-11-14

### Bugfixes

- Bypass the cache for requests with a non-empty `Authorization` or `Cookie` header by
  default. Add `cache_authenticated=True` to opt in with an identity-aware `key_builder`;
  opting in with the default key builder raises `ValueError` for authenticated requests.
  Backend error logs now report only the endpoint, namespace, and exception type; they no
  longer include the cache key, exception message, or traceback.
  Clear or rotate the cache namespace when upgrading from versions that cached authenticated
  responses. [#12](https://github.com/agustin18/fastapi-cache/issues/12)
- InMemory backend: `expire=None` now means no expiration instead of immediate expiry, and each
  backend instance has its own store and lock. Existing process-local entries are not shared
  between instances; use a shared backend for cross-process caching. [#13](https://github.com/agustin18/fastapi-cache/issues/13)
- Emit `Cache-Control: max-age` only when the effective expiry is valid and non-negative.
  `expire=None` and no-expiration InMemory hits no longer produce `max-age=None` or
  `max-age=-1`; `ETag` and the cache-status header are still emitted. `expire=0` keeps the
  legacy fallback to the global `expire` value. [#14](https://github.com/agustin18/fastapi-cache/issues/14)
- Use a stable SHA-256 digest for the ETag and emit it as a quoted weak validator
  (`W/"<digest>"`). `If-None-Match` now uses weak comparison, supports comma-separated lists
  and `*`, and is evaluated on both cache hits and misses, including after
  `Cache-Control: no-cache`. Malformed entity-tags are ignored. The ETag value changes once
  when upgrading; clients revalidate and receive the new value. [#15](https://github.com/agustin18/fastapi-cache/issues/15)
- Namespace the internal `_spec_type` marker as `__fastapi_cache_spec_type__` so user payloads
  with `_spec_type` are preserved. `JsonCoder` now caches only simple `JSONResponse` objects
  (status `200`, `application/json`, no custom headers, no background task) and bypasses other
  non-JSON responses (`StreamingResponse`, `FileResponse`, `RedirectResponse`, plain `Response`,
  templates). Responses with `Set-Cookie`, `Cache-Control: no-store`/`private`, or a background
  task are never cached, regardless of the coder. The injected `response` object is also
  checked before a cache read and before writing; cookies, `Cache-Control: no-store`/`private`,
  background tasks, non-`200` statuses, and custom headers bypass the cache. `PickleCoder` caches serializable response
  objects it can reproduce faithfully and bypasses streaming, file, and template responses. Old
  cache entries written with `_spec_type` are treated as user data; flush the namespace if you
  cache `datetime`/`date`/`Decimal` values. [#16](https://github.com/agustin18/fastapi-cache/issues/16)

### Improved Documentation

- Document the published `0.3.0a1` release and pin the alpha install commands. [#11](https://github.com/agustin18/fastapi-cache/issues/11)
- Document the `0.3.0a2` release status, pin the alpha install commands, and record the tested
  Redis/redis-py compatibility. The auth/privacy, InMemory, `Cache-Control`, ETag,
  `_spec_type`, and response-bypass fixes are now available in `0.3.0a2`. [#17](https://github.com/agustin18/fastapi-cache/issues/17)

## [0.3.0a1](https://github.com/agustin18/fastapi-cache/tree/v0.3.0a1) - 2026-11-14

### Bugfixes

- Avoid caching explicitly returned `Response` objects with status codes >= 400. Adapted from upstream PR #575 by RitiGrover. [#2](https://github.com/agustin18/fastapi-cache/issues/2)
- Add opt-in `TypedJsonCoder` for Pydantic v2 typed restoration. `JsonCoder` keeps the legacy decoded behavior; Pydantic v1 and unsupported annotations fall back; validation errors propagate. Adapted from upstream PR #576 by bezff. [#4](https://github.com/agustin18/fastapi-cache/issues/4)
- Fix `clear(key=...)` so it deletes only the requested key, and require the `:` boundary for
  namespace clears in InMemory and Redis. Redis standalone now uses `SCAN`/`UNLINK`; Redis
  Cluster namespace clearing raises `NotImplementedError`. Memcached/DynamoDB clear remains
  unsupported. [#7](https://github.com/agustin18/fastapi-cache/issues/7)

### Improved Documentation

- Document and verify the legacy compatibility matrix: Python 3.8/3.9, FastAPI 0.111.1, and
  Pydantic 1.10.27/2.8.2. Add a legacy CI job and a Python 3.8 wheel smoke test. No runtime
  behavior changes. [#5](https://github.com/agustin18/fastapi-cache/issues/5)

### Misc

- Bump the transitive `certifi` dev/test dependency from 2024.7.4 to 2026.10.23. [#6](https://github.com/agustin18/fastapi-cache/issues/6)
- Add a manual TestPyPI publishing workflow with a separate `testpypi` environment and Trusted Publisher. It never runs on `release: published`. [#8](https://github.com/agustin18/fastapi-cache/issues/8)
- Make PyPI publishing manual-only by removing the `release: published` trigger. [#9](https://github.com/agustin18/fastapi-cache/issues/9)

## 0.3.0a0

- Community-maintained stable fork of fastapi-cache2, based on v0.2.2.
- Distribution renamed to `fastapi-cache-stable`; the `fastapi_cache` import and public API are unchanged.
- Declare `jinja2` as a direct dependency; the `starlette.templating` import in `coder.py` requires it.
- This is an alpha to reserve the PyPI distribution name. The 0.3.0 release will include the P0 correctness fixes and compatibility tests.

## 0.2

### 0.2.1
- Fix picklecoder
- Fix connection failure transparency and add logging
- Add Cache-Control and ETag on first response
- Support Async RedisCluster client from redis-py

### 0.2.0

- Make `request` and `response` optional.
- Add typing info to the `cache` decorator.
- Support cache jinja2 template response.
- Support cache `JSONResponse`
- Add `py.typed` file and type hints
- Add TestCase
- Fix cache decorate sync function
- Transparently handle backend connection failures.

## 0.1

### 0.1.10

- Add `Cache-Control:no-cache` support.

### 0.1.9

- Replace `aioredis` with `redis-py`.

### 0.1.8

- Support `dynamodb` backend.

### 0.1.7

- Fix default json coder for datetime.
- Add `enable` param to `init`.

### 0.1.6

- Fix redis cache.
- Encode key builder.

### 0.1.5

- Fix setting expire for redis (#24)
- Update expire key

### 0.1.4

- Fix default expire for memcached. (#13)
- Update default key builder. (#12)

### 0.1.3

- Fix cache key builder.

### 0.1.2

- Add default config when init.
- Update JsonEncoder.

### 0.1.1

- Add in-memory support.

### 0.1.0

- First version release.
