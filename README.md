# Proofline

A GitHub pull-request reviewer for small Python logic regressions. It generates executable checks from the trusted base revision, reproduces the failure on the proposed change and tries a bounded set of edits inside disposable Docker containers. A verified suggestion includes the failing case, the exact commit, a test receipt and the proposed diff.

[See the bot’s review on the demo PR](https://github.com/phatnguyen196-solverboiz/proofline/pull/1#issuecomment-7339335822) · [Read the 30-PR benchmark](#historical-evaluation)

## Follow one order through the review

The sample shipping policy charges $5 below $50 and offers free delivery starting at $50. Changing `>=` to `>` still passes the original small-order and large-order tests. Proofline generates orders worth $49, $50 and $51 from the policy in `proofline.json`. Only the $50 order exposes the regression. On draft PR #1, all five existing tests passed on the proposed change. The new $50 check failed. Restoring the inclusive comparison passed all five generated checks and all five existing tests in a fresh container. [Generated unittest](demo/evidence/test_regression.py) · [Run receipt](demo/evidence/review.json)

To replay the exact demo with Docker, run these commands from a clone of the repository. The last command writes the generated unittest, JSON receipt and Markdown review to the evidence directory.

```sh
git fetch origin refs/pull/1/head
docker pull python:3.14-slim
python -m agent.cli --base 4b480e2c64ba6417e2c3956544e692668f4d1ec0 --head 4f6ac1e3eaf9189f024bd17225ef46236384dd5d --out evidence
```

## Review loop

1. **Read the change.** Read immutable Git trees with `git cat-file`. The reviewed module and test directory come from the base revision's configuration. Only bounded regular Python and data files enter the sandbox.
2. **Generate tests.** Turn trusted docstring examples into executable doctests. Generate lower, exact and upper boundary probes from declarative integer thresholds.
3. **Reproduce.** Run the same plan and the repository's configured unittest suite on the base and then on the proposed head. A failing baseline, an unavailable dependency, or a timeout yields an abstention.
4. **Propose.** Enumerate single-token comparison and arithmetic edits on changed lines. The default planner is deterministic and uses zero model tokens. An optional model orders these candidates before testing.
5. **Verify.** Try at most four candidates in fresh containers. Require a nonempty passing generated suite and a passing existing suite with at least the baseline test count. The bot posts a suggested diff only for a verified same-repository PR. Forks receive a read-only workflow report and artifact.

The report is evidence for the tested inputs. Changed specifications, multi-file repairs, dependencies outside the image, and bugs that the trusted examples do not exercise can all lead to missed findings. A passing patch still needs human review.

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

| Observation | Measured result |
| --- | ---: |
| Historical fixes replayed | 30 |
| Older versions with a reproduced test failure | 21/30 |
| Candidate patches passing the initial suite | 3/30 |
| Candidates passing additional challenges | **0/3** |
| Reviews ending without a patch suggestion | 27/30 |
| Mean review time, excluding snapshot downloads and additional challenges | 2.02 seconds |
| Model API cost per review with the offline planner | $0 |

All three proposed patches passed the examples used to select them. Additional tests exposed a failure in every candidate. The upstream fixes passed the same additional checks. These checks were written after candidate selection and cover EMA window sizes, repeated sort keys and objects that implement only less-than comparisons. A count below is the number of executed checks, including setup statements.

| Historical PR | Additional checks | Merged upstream code | Candidate patch |
| --- | ---: | --- | --- |
| [Moving average #15492](https://github.com/TheAlgorithms/Python/pull/15492) | 5 | Passed | Failed |
| [Tree sort #15381](https://github.com/TheAlgorithms/Python/pull/15381) | 390 | Passed | Failed |
| [Flash sort #15380](https://github.com/TheAlgorithms/Python/pull/15380) | 388 | Passed | Failed |

The reviewer demonstrated regression detection on this sample. General repair accuracy remains unestablished. The shipping demo is separate from the historical evaluation. [Per-PR receipts](benchmark/measured-results.json) · [GitHub Actions run](https://github.com/phatnguyen196-solverboiz/proofline/actions/runs/46840802913) · [Additional test definitions](tools/holdout.py)

[30 pinned upstream bug fixes](benchmark/manifest.json) from TheAlgorithms/Python form a retrospective single-module replay. For each merged fix, the harness downloads the fixed module and its first-parent version. It treats the fixed version as the passing base and the older version as the suspected regression. Fixed-version doctests supply the oracle. Candidate generation uses the diff to locate changed lines and only sees the buggy source when constructing replacements.

This setup can benefit from tests added with the fix and has no access to the full upstream suite. Cases with extra dependencies, unsupported edits, and no executable examples stay in the denominator. Run `python tools/benchmark.py` after pulling the image, or dispatch **Replay 30 historical fixes** in Actions. The JSON artifact contains one receipt per PR. Model API cost is zero in this configuration. Runner time and compute charges are separate.

## Execution boundaries

The review job checks out the base revision. Untrusted code runs as UID 65534 with a read-only root, read-only source mounts, no external network, no Linux capabilities, a 16 MB temporary filesystem, one CPU, 192 MB of memory and a 40-process limit. The host enforces a per-run deadline. The sandbox receives no repository token or Docker socket. A separate comment job receives the evidence artifact and checks the current PR head before publishing. Containers share the runner kernel. Use disposable runners for public contributions.

[GitHub Actions security reference](https://docs.github.com/en/actions/reference/security/secure-use) · [Docker run options](https://docs.docker.com/reference/cli/docker/container/run/)
