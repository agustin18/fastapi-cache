# V1a — local installed qualification (candidate, not release signoff)

Refs #97, #49, #53, #100, #111, #112. T1b #165 is merged in development.
This independent infrastructure track can run while T2a is reviewed.
V1b remains required on the integrated candidate after T2b. No runtime,
dependency, version, published API or prior release changes.

## Installed correctness

Extend existing C4 seven-lane wheel/sdist isolation matrix (CPython
3.8–3.14) with separate execution of test_tags.py,
test_inmemory_tags_core.py and test_tags_installed.py from outside the
checkout. Assert actual site-packages import, pip check, artifact SHA,
no skips in local tag suite (Redis extra installed for rejection test).
Upload JUnit evidence per Python. Existing C4 tests and Phase B remain
unchanged. New test checks pre-T1 golden key bytes, omitted/empty tags
sharing, tagged isolation and clear of both key spaces during rollback.
This is an in-process toggle/namespace-clear model, not a real mixed
old/new process or Redis rollback qualification.

## Descriptive performance

Separate V1a workflow, Python 3.12, published 0.8.0 wheel hash pinned,
candidate wheel built from exact HEAD, identical frozen dependencies
and pip check in both isolated venvs. Three fresh-process modes:
published app scope, candidate app scope tags off, candidate tags on.
PR smoke: one round, 128 measured ASGI hits after 16 warmups; manual
full: three rotating rounds, 1,024 measured hits each. All assert status,
payload and actual HIT. Retain every HTTP duration, median only; no p99
or throughput/production claim.

Backend-only scaling uses 10, 100, 1,000 and 10,000 entries at equal
capacity, 1/8 memberships in tagged mode. Measure fill and one removal
per case/round, verify exact count, metadata cardinality and no leaked
tickets/index. Untagged namespace clear and tagged OR invalidation are
different operations, not equivalent performance ratios. Repeat fill in
a separate tracemalloc run; live/peak traced Python allocations are not
RSS, allocator totals or Redis server memory. No tracemalloc on timed
samples. Record CPU/OS/memory, SHA, profile, version, dependencies and
raw JSON. No acceptance threshold; #100 independent hardware remains.
No claim of TTL/LRU churn benchmark yet (correctness covered by installed
core tests); add churn, real Redis, full rollback and cross-process
fault/concurrency evidence in V1b.

All results NOT RUN until CI on exact HEAD. Hosted-runner results are
descriptive; neither a pass nor a green CI is release or security signoff.
