# V1b — integrated installed tags qualification

Refs #97, #49, #53, #100, #111, #112, #102, #95. T2b #169 merged
at c099d9d; this integrated qualification merged in #170 at 856443f.
V1a and the source transport qualification are historical evidence, not
substitutes for this gate. Exact-HEAD CI passed for the merged PR; the
manual idle-horizon probe is separate from the PR gate. No runtime
changes, dependency changes, version bump, tag or publication.

## Immutable inputs and installed matrix

Build the exact HEAD wheel and sdist once. Twine check both; record
SHA256SUMS, source SHA and candidate metadata version. Download and
verify published 0.8.0 wheel SHA256
4a7d200744424f88bfaee2a4b1fc6958e138aa86236c1906964d3cda41861bd1.
All nine consumer jobs download the same artifacts and verify the
manifest and checkout SHA. V1b build evidence is separate from the
future Phase B staging/release artifact; it does not approve publishing
a development wheel carrying the 0.8.0 metadata version.

Seven CPython lanes 3.8–3.14, each fresh venv for published baseline,
candidate wheel and candidate sdist. Install pinned redis-py 5.2.1,
freeze and match all other dependencies, pip check. Test outside the
checkout, verify installed origin and feature identity (candidate can
still have the same version string as published). Real Redis 7.4.12.
Run local T1, Redis T2b, wire faults, K1 and compatibility suites with
zero skips. Run existing C1/C3/C4/auth/Vary regression suites separately
and retain explicit skip reasons and JUnit, never infer a skipped
regression as evidence. The real Redis suites include limits,
cross-process fencing, OOM, corruption, partial scripts, HTTP
cancellation, lost response, timeout and no replay. No new dependency
range or HA/TLS/Cluster support claim.

Rollback probe runs three separate interpreter processes for each
candidate format and Python: published seed in DB13, candidate migration
to fresh DB14, published rollback to DB13 after candidate drain.
Verify identical ordinary physical key bytes and readable raw values across
versions, MISS/HIT, tag-set separation and invalidation, zero tickets,
namespace clear before rollback so old cached revisions cannot resurface.
Offline cleanup of only candidate reserved namespace/family retains
foreign sentinel; no mixed-version writers or FLUSHDB. Verify both
probe databases clean afterward. Same exact published wheel and
matched dependencies, not merely toggling a flag in the candidate.

## Full descriptive measurement (required PR job)

Python 3.12, same verified baseline/candidate wheels, matching frozen
dependencies, disposable DB12, four fresh processes in each of four
rotating rounds: published, candidate default-off, candidate opted-in
but ordinary app key, candidate tagged. 1,024 sequential ASGI HTTP
HIT samples after 16 warmups per mode/round. Actual response correctness
and one endpoint execution required. Includes client qualification
round trips, not isolated Lua CPU or production HTTP latency.
All raw ns samples, medians/max and cardinalities retained.

Each mode measures 10/100/1,000/4,096 Redis entries; tagged mode 1/8
tags, full 32,768 memberships at cap. Verify exact live counts and
zero metadata debt after invalidation. Record per-write wall time,
removal wall time and Redis INFO used_memory before/after; delta includes
allocator/server overhead and is not exact index memory or peak RSS.
OR invalidation and namespace SCAN clear are different operations.
No percentile certification or comparisons of unlike operations as
equivalent. Real Redis TTL churn: four batches of 64 one-second entries,
server-observed expiry barrier, bounded debt and zero expired live count.
Local churn at capacity 100/1,000, three capacity cycles, fixed clock LRU
and deterministic simulated-clock TTL expiry (timing clock remains real);
check capacity and reverse membership. No cross-host or latency budget;
#100 independent hardware remains open.

## Actual maximum idle horizon (manual, not PR gate)

Separate Python 3.12 installed-wheel Redis 7.4.12 service. Register
a 3,600s tagged value and a refresh ticket that is deliberately not
released. Observe server time, existence and the actual common absolute
deadline without changing the clock, TTL or metadata. Verify payload
expiry followed by the 120s metadata grace, all seven keys gone by
deadline, at least 3,700s real monotonic elapsed, new incarnation,
rejection of old ticket and successful fresh registration. Retain
periodic observations. This is intentionally a long-running
`workflow_dispatch` probe, not accelerated expiry or a timing
certification. It requires more than 3,700s of real time, so it is not
part of the PR gate. Ordinary Redis server probes do not renew metadata.
No flush.

## Audit boundary

Require successful exact-HEAD artifacts, all 7 installed lanes (14
candidate installations and rollback sequences) and complete 16-run
performance evidence for PR qualification. The manual idle-horizon probe
remains release evidence and must be run explicitly when that evidence
is required. Record all applicable checks/workflows and unexpected
skips, preserve prior gate policies. After V1b approval, release staging
must build and qualify its own final artifacts, run Phase B/security and
separately approved registry promotion. #97/#49 remain open until
release; #53/#100/#111/#112/#102 residuals remain.
