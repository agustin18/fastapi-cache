# 0.9.0 release status and provenance

**Published:** 2026-11-28 on [PyPI](https://pypi.org/project/fastapi-cache-stable/0.9.0/)
and the GitHub Releases page.

## Final release record

| Item | Evidence |
| --- | --- |
| Release type | Minor: opt-in safe parameter filtering, bounded InMemory/standalone Redis tags, experimental DynamoDB TTL correction and integrated V1b qualification; legacy defaults unchanged |
| Final source SHA | `1233c0ae3bde4f96996b496c4e45e3431bd40f35` |
| Annotated tag | `v0.9.0` (tag object `5c58c0424f8ebbbeccde42a1bc92fe73417c6557`) |
| Phase B | [run 46197054217](https://github.com/agustin18/fastapi-cache/actions/runs/46197054217), attempt 1, 25/25 jobs |
| TestPyPI | [run 46197570306](https://github.com/agustin18/fastapi-cache/actions/runs/46197570306), hashes matched |
| PyPI | [run 46197724665](https://github.com/agustin18/fastapi-cache/actions/runs/46197724665), hashes matched |
| GitHub Release | [v0.9.0](https://github.com/agustin18/fastapi-cache/releases/tag/v0.9.0) |
| Wheel SHA-256 | `6b659873f19fc70e8ad878d35cf5ea4411b13c756e7a4098da0890d3053a222a` |
| Sdist SHA-256 | `8156a9280cbc61c4b4ef7d3a958a77ea2f94f10c64f45a193236a0215b3369bd` |
| Phase B artifact | `migration-phase-b-0.9.0-distributions` |
| Security delta | 120/120 records, 21 unchanged open, 0 new/reopened/review-required, comparison complete, exit 0 |

The wheel metadata long description is `README_PYPI.md`; it describes 0.9.0
and the correct install pins. The public README and documentation point at
0.9.0 after publication. The manual maximum idle-horizon probe remains a
separate `workflow_dispatch` evidence option; it was not part of the merged
V1b PR gate.

## Scope and residual boundaries

0.9.0 ships opt-in `exclude_params` filtering and app-scoped tags for bounded
InMemory and the qualified standalone Redis profile, plus the experimental
DynamoDB direct-read TTL correction. The legacy singleton, default keys and
ordinary Redis behavior remain compatible. Redis tags require redis-py 5.2.1,
Redis 7.4 standalone, finite socket timeout and `noeviction`; Cluster,
Sentinel, TLS, HA, retry/repair, automatic tenant detection and unbounded
cleanup are outside this release.

`#53` hidden tenant/context remains application-owned; `#100` performance
evidence is descriptive only; `#97` and `#49` remain open through publication
for their residual limits; `#45` remains experimental and `#102` advanced
Redis profiles remain outside 0.9.0. `#111`/`#112` keep their broader residual
scopes. Pickle requires trusted storage and an ETag is not authorization.
