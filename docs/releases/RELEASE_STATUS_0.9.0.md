# 0.9.0 release status — promotion candidate

**Status:** promotion candidate, not published. No annotated tag, Phase B final
run, TestPyPI artifact or PyPI artifact exists for 0.9.0. The current
published release remains [0.8.0](RELEASE_STATUS_0.8.0.md).

| Item | Current state |
| --- | --- |
| Source version | `0.9.0` |
| Published docs marker | `0.8.0` (unchanged) |
| Current published release | `0.8.0` |
| Final source SHA | Pending promotion merge and freeze |
| Final Phase B | Not run |
| Exact wheel/sdist hashes | Not built for publication |
| TestPyPI | Not run |
| PyPI | Not run |
| Annotated tag | Not created |

The merged implementation and V1b evidence are at source commit
`856443fc85b9b0f4d804fba3cebf9c5681dbde7b`. V1b passed its installed,
rollback and descriptive performance gates; the real maximum idle-horizon
probe is manual-only because it requires more than 3,700 seconds of wall
time. It is not a PR gate and does not constitute final Phase B evidence.

The final Phase B must build the exact released source. TestPyPI/PyPI
publication, tag creation and the GitHub Release remain separate,
explicitly authorized actions. No existing 0.8.0 artifact or approval is
reused for 0.9.0.
