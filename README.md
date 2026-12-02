# Proofline

A GitHub pull-request reviewer for small Python logic regressions. It generates executable checks from the trusted base revision, reproduces the failure on the proposed change and tries a bounded set of edits inside disposable Docker containers. A verified suggestion includes the failing case, the exact commit, a test receipt and the proposed diff.

[See the bot’s review on the demo PR](https://github.com/phatnguyen196-solverboiz/proofline/pull/1#issuecomment-7339335822) · [Read the 30-PR benchmark](#historical-evaluation)

## Follow one order through the review

The sample shipping policy charges $5 below $50 and offers free delivery starting at $50. Changing `>=` to `>` still passes the original small-order and large-order tests. Proofline generates orders worth $49, $50 and $51 from the policy in `proofline.json`. Only the $50 order exposes the regression. On draft PR #1, all nine existing tests passed on the proposed change. The new $50 check failed. Restoring the inclusive comparison passed all five generated checks and all nine existing tests. The reviewer then compared 22 repeatable inputs. The proposed revision disagreed at $50, and the suggested patch matched on all 22. [Generated unittest](demo/evidence/test_regression.py) · [Run receipt](demo/evidence/review.json)

To replay the exact demo with Docker, run these commands from a clone of the repository. The last command writes the generated unittest, JSON receipt and Markdown review to the evidence directory.

```sh
git fetch origin refs/pull/1/head
docker pull python:3.14-slim
python -m agent.cli --base 30cfca56cf94a5dd97a937398442cae2c4a19a70 --head dbbffece67cd7d2e6e3dff23fc936e3efb73d8d1 --out evidence
```

## Review loop

1. **Read the change.** Read immutable Git trees with `git cat-file`. The reviewed module and test directory come from the base revision's configuration. Only bounded regular Python and data files enter the sandbox.
2. **Generate tests.** Turn trusted docstring examples into executable doctests. Generate lower, exact and upper boundary probes from declarative integer thresholds.
3. **Reproduce.** Run the same plan and the repository's configured unittest suite on the base and then on the proposed head. A failing baseline, an unavailable dependency, or a timeout yields an abstention.
4. **Propose.** Enumerate comparison and arithmetic edits on changed lines. When two ordered branches handle strictly smaller and strictly larger keys, also try an inclusive fallback for equal keys. The default planner is deterministic and uses zero model tokens. An optional model orders these candidates before testing.
5. **Verify.** Try at most four candidates in fresh containers. Require a nonempty passing generated suite and a passing existing suite with at least the baseline test count. A candidate that passes these tests must also pass the behavioral comparison below. The bot posts a suggested diff only for a verified same-repository PR. Forks receive a read-only workflow report and artifact.

The report is evidence for the tested inputs. Changed specifications, multi-file repairs, dependencies outside the image, and bugs that the trusted examples do not exercise can all lead to missed findings. A passing patch still needs human review.

## How a test-passing patch can be rejected

Proofline derives up to 64 additional function calls from trusted doctest inputs and configured thresholds. Examples include neighboring integers, empty or repeated sequences, reordered inputs and different argument lengths. A module declaring a less-than-only protocol can also receive distinct objects with equal keys.

The base revision runs twice in fresh containers. Its observations must repeat, at least four inputs must produce supported results, and at least one must distinguish the proposed revision from the base. For each eligible input, the candidate must match the base on result type, value and mutations to list arguments. The review receipt records the probe arguments and the indices of mismatches. Errors, timeouts and insufficient evidence withhold the suggestion.

This comparison assumes the base behavior should be preserved for the generated inputs. It can suppress intentional behavior changes. The observation format covers simple values, bounded sequences and iterators. Stateful applications, external dependencies and other return types need separate tests.

## Run locally

Install Python 3.11 or newer, Git and Docker with Linux containers. Run from the repository root:

```sh
docker pull python:3.14-slim
python -m unittest discover -s tests -v
python -m agent.cli --base <base-commit> --head <head-commit> --out evidence
```

Read `evidence/review.md` for the review and `evidence/review.json` for the generated plan, failed cases, attempted changes and timing. No application branch is modified. The sample uses only the Python standard library.

For optional model-assisted ordering, configure `OPENAI_API_KEY` and `PROOFLINE_MODEL` locally and pass `--model-rank`. The planner sends up to 32 short edit labels and a failure summary, requests at most 100 output tokens, allows one request, and falls back to the deterministic order if the response is unusable. Models never select shell commands. The default GitHub workflow uses the offline planner.

## Historical evaluation

| Same 30 revisions | Original reviewer | With behavioral checks |
| --- | ---: | ---: |
| Historical regressions reproduced | 21/30 | 21/30 |
| Patch suggestions issued | 3 | 1 |
| Issued suggestions passing the additional evaluation | 0/3 | 1/1 |
| Reviews ending without a suggestion | 27 | 29 |
| Mean review time, excluding downloads and post-selection evaluation | 2.02 s | 3.08 s |
| Model API cost per review | $0 | $0 |

| Previously failing case | What happened in the new review |
| --- | --- |
| [Moving average #15492](https://github.com/TheAlgorithms/Python/pull/15492) | The candidate still passed the examples. It disagreed with the base on 9 of 29 repeatable inputs. The reviewer withheld it. |
| [Tree sort #15381](https://github.com/TheAlgorithms/Python/pull/15381) | An inclusive fallback retained equal keys using the existing less-than comparison. The new patch matched all 50 repeatable inputs and passed all 390 post-selection checks, including setup statements. |
| [Flash sort #15380](https://github.com/TheAlgorithms/Python/pull/15380) | One of 47 repeatable inputs exposed the bad loop-boundary change. The reviewer withheld it. |

The original failures informed this revision. Both versions use the same 30 modules and the same evaluation checks for these three cases. Only one new suggestion reached the post-selection evaluation. A larger, previously unseen set would be needed to estimate general repair precision. The shipping demo is separate from the benchmark.

[Original per-PR receipts](benchmark/measured-results.json) · [New per-PR receipts and probe inputs](benchmark/behavior-results.json) · [Measured GitHub Actions run](https://github.com/phatnguyen196-solverboiz/proofline/actions/runs/46845145566) · [Post-selection checks](tools/holdout.py)

[30 pinned upstream bug fixes](benchmark/manifest.json) from TheAlgorithms/Python form a retrospective single-module replay. For each merged fix, the harness downloads the fixed module and its first-parent version. It treats the fixed version as the passing base and the older version as the suspected regression. Fixed-version doctests supply the oracle. Candidate generation uses the diff to locate changed lines and only sees the buggy source when constructing replacements.

This setup can benefit from tests added with the fix and has no access to the full upstream suite. Cases with extra dependencies, unsupported edits, and no executable examples stay in the denominator. Run `python tools/benchmark.py` after pulling the image, or dispatch **Replay 30 historical fixes** in Actions. The JSON artifact contains one receipt per PR. Model API cost is zero in this configuration. Runner time and compute charges are separate.

## Execution boundaries

The review job checks out the base revision. Untrusted code runs as UID 65534 with a read-only root, read-only source mounts, no external network, no Linux capabilities, a 16 MB temporary filesystem, one CPU, 192 MB of memory and a 40-process limit. The host enforces a per-run deadline. The sandbox receives no repository token or Docker socket. A separate comment job receives the evidence artifact and checks the current PR head before publishing. Containers share the runner kernel. Use disposable runners for public contributions.

[GitHub Actions security reference](https://docs.github.com/en/actions/reference/security/secure-use) · [Docker run options](https://docs.docker.com/reference/cli/docker/container/run/)
