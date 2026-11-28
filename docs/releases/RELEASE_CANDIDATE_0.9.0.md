# 0.9.0 release candidate — promotion checklist

**Status:** published 2026-11-28. This checklist is retained as the final
pre-release and promotion record. The immutable `v0.9.0` source remains
`1233c0ae3bde4f96996b496c4e45e3431bd40f35`; later docs/provenance commits do not
change the released artifact.

## Scope

- K1 opt-in default-key filtering for explicit service dependencies (#49 / #159).
- T1–T2 opt-in app-scoped tags for bounded InMemory and standalone Redis
  (#97 / #161, #164, #165, #166, #168, #169).
- V1a and V1b installed, rollback and descriptive performance qualification
  (#167, #170).
- Experimental DynamoDB direct-read TTL correction (#45 / #162).
- CI separation and post-0.8 documentation reconciliation (#160, #156, #157).
- No new release slice beyond this scope, no C5, no Redis HA/Cluster/TLS claim
  and no automatic tenant isolation.

## Included source identity

| Item | Value |
| --- | --- |
| Promotion version | `0.9.0` |
| Staging merge | `59dc8ac7edd880d8d75134368e444177d66e5ff4` |
| K1 squash | `a772903` |
| T0 | `40036cb` |
| T1a | `3e8c010` |
| T1b | `7747f4b` |
| T2a | `fb9179c` |
| V1a | `1c660df` |
| T2b.1 | `383d081` |
| T2b | `c099d9d` |
| V1b | `856443f` |
| DynamoDB TTL | `93b9184` |
| Final source SHA | `1233c0ae3bde4f96996b496c4e45e3431bd40f35` |
| Promotion merge | `1233c0a` |
| Annotated tag | `v0.9.0` (tag object `5c58c0424f8ebbbeccde42a1bc92fe73417c6557`) |
| Phase B | [run 46197054217](https://github.com/agustin18/fastapi-cache/actions/runs/46197054217), 25/25 |
| TestPyPI | [run 46197570306](https://github.com/agustin18/fastapi-cache/actions/runs/46197570306) |
| PyPI | [run 46197724665](https://github.com/agustin18/fastapi-cache/actions/runs/46197724665) |
| Wheel SHA-256 | `6b659873f19fc70e8ad878d35cf5ea4411b13c756e7a4098da0890d3053a222a` |
| Sdist SHA-256 | `8156a9280cbc61c4b4ef7d3a958a77ea2f94f10c64f45a193236a0215b3369bd` |

## Risk and residual scope

The following are accepted for the 0.9.0 scope only with the documented
limits. None of these issues is closed by the release.

| Issue | 0.9.0 disposition |
| --- | --- |
| #97 tags | Opt-in bounded InMemory and standalone Redis tags; Redis requires the exact qualified redis-py 5.2.1 / Redis 7.4 standalone profile. No Cluster, Sentinel, TLS, HA, retry/repair or tenant detection. |
| #49 filtering | Only explicit, zero-argument service dependencies and supported scalar key material. Unsupported or ambiguous configurations bypass caching. #53 hidden context remains application-owned. |
| #45 DynamoDB | The direct-read TTL correction is included, but DynamoDB remains experimental, `clear` is unsupported and no real-service parity is claimed. |
| #100 performance | V1b is descriptive evidence only; no latency, p95/p99, throughput or no-regression certification. |
| #53 hidden tenant/context | No automatic isolation; validated identity-aware builders and explicit bypass remain required. |
| #102 Redis resilience | HA/TLS/Sentinel/Cluster profiles remain outside this release. |
| #111/#112 | Broader residual scopes remain open; no new general backend or recovery contract is claimed. |

The release notes must not claim automatic tenant safety, Redis HA/Cluster
support, unbounded metadata cleanup or performance certification. The manual
maximum idle-horizon probe is not a PR gate; if used as release evidence it
must be run explicitly through `workflow_dispatch`.

## Promotion gates

- [x] Functional scope frozen for K1, T1/T2 and V1b.
- [x] Source version advanced to `0.9.0`; `PUBLISHED_VERSION` remains `0.8.0`.
- [x] Release notes, candidate checklist and staging status prepared.
- [x] V1b installed/performance workflow passed on the merged source; the
  manual idle-horizon probe remains separate.
- [x] Review release notes and risk matrix.
- [x] Final source SHA and manual Phase B on that exact source.
- [x] Fresh authenticated Dependabot delta and independent wheel/sdist review.
- [x] TestPyPI exact-byte check.
- [x] Separate PyPI authorization, annotated `v0.9.0` tag and GitHub Release.
- [x] Published-byte verification, docs deployment and provenance record.

## Publication sequence

1. Merge this promotion PR after review.
2. Freeze the final `stable` SHA; run the manual Phase B on that SHA.
3. Verify wheel/sdist hashes and the fresh security delta independently.
4. Create the annotated `v0.9.0` tag and publish to TestPyPI.
5. Verify exact bytes, then obtain separate PyPI authorization.
6. Publish to PyPI, create the GitHub Release, deploy docs and record
   provenance in a follow-up promotion PR.

No tag or upload is part of the promotion PR.
