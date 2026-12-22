# Repro Agent

An agent, in development, that will turn a bug report for a Python project into a pytest test that fails because of that bug. It is for maintainers of projects that use pytest, who often have to reproduce a bug by hand before they can fix it.

**Status:** the evaluation environment works. The agent itself is not built yet: no LLM has been called and there is no fail-to-pass result.

## Result so far

**Environment check: [20 of 20 instances pass](https://github.com/vnktadithya/Repro-Agent/blob/50c729b32781546e734214b5b38a6cb917819f40/evals/results/env_check_v1_dev_20261218-160255.json#L3-L4)** (eval set v1, dev split, Dec 18, 2026). The bar, [set before the run](https://github.com/vnktadithya/Repro-Agent/blob/4bcdd371a4773f79e7d53dbeed521a2e27753829/DESIGN.md?plain=1#L20), was 70%, or 14 of 20.

An instance is one real GitHub issue that has already been fixed in an open-source project. For each one, the check runs existing tests from the project at the commit just before the fix. It passes if pytest exits with 0 or 1 and reports at least one passed test.

| Project | Instances | Passed |
|---|---|---|
| astroid | 5 | 5 |
| pvlib-python | 4 | 4 |
| pydicom | 4 | 4 |
| sqlfluff | 4 | 4 |
| marshmallow | 2 | 2 |
| pyvista | 1 | 1 |

This shows that the projects' tests run in the sandbox. It says nothing yet about how well an agent can reproduce bugs.

Data: [summary and one row per instance](evals/results/env_check_v1_dev_20261218-160255.json), [raw pytest output](evals/results/env_check_v1_dev_20261218-160255/).

### Known limitation

One passing instance is not clean: `pydicom-901` had [1 failed test and 6 errors next to 1,168 passed tests](https://github.com/vnktadithya/Repro-Agent/blob/50c729b32781546e734214b5b38a6cb917819f40/evals/results/env_check_v1_dev_20261218-160255.json#L280-L286). The cause is not confirmed yet.

## How the check works

1. **Image.** Each instance has a Docker image built with [SWT-bench](https://github.com/logic-star-ai/swt-bench), using [pinned dependencies](kill_criteria/pins/) where the original setup no longer worked. The image ID is recorded, and an instance is not run if its tag points to a different image.
2. **Sandbox.** The tests run in a new container with [no network, a non-root user and all Linux capabilities dropped](https://github.com/vnktadithya/Repro-Agent/blob/50c729b32781546e734214b5b38a6cb917819f40/repro_agent/sandbox.py#L95-L102). Each run is limited to 4 GiB of memory, 2 CPUs, 512 processes and 15 minutes.
3. **Verdict.** The pytest output is parsed into a pass, or a failure labelled as an environment problem or a harness problem. Failed instances stay in the total of 20.

## Eval set

Version 1 has [20 dev instances and 276 held-out instances](https://github.com/vnktadithya/Repro-Agent/blob/50c729b32781546e734214b5b38a6cb917819f40/evals/sets/v1/manifest.json#L25-L32) from [SWE-bench Lite](https://huggingface.co/datasets/princeton-nlp/SWE-bench_Lite). The held-out set is the Lite test split without the 24 instances that SWT-bench excludes. The files are frozen, and any change becomes version 2.

The loader separates what the agent may see (such as the issue text and base commit) from what only the grader may see (the fix and its tests).

## Run the tests

From the repo root, on Linux:

```bash
pip install -r requirements.txt
python -m pytest -q
```

Without Docker, the sandbox tests that need it are skipped.

Repeating the 20-instance check needs the 20 images, which are built locally and not published.

## Next

1. The fail-to-pass metric: does a generated test fail before the fix and pass after it?
2. The agent loop.
3. The first fail-to-pass result on the 20 dev instances.

## More

- [DESIGN.md](DESIGN.md): users, decisions and how the eval set was built
- [BUILDLOG.md](BUILDLOG.md): what was built, measured and found, by date

## License

[MIT](LICENSE). Third-party material: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).