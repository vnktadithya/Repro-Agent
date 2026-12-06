# DESIGN.md — Repro Agent
v0 · Mon Nov 30, 2026 · status: draft

## 1. User
The users of this product are the maintainers of the python repositories whose test suites run on `pytest`. 

## 2. Problem
* When a bug report arrives without a minimal sample to reproduce the exact bug or without a way to reproduce it, maintainers or the ones solving the issue has to reproduce it themselves, confirm the bug and then fix it.
* I do open-source contributions to the `OpenHands/software-agent-sdk` repository. Whenever I file an issue, I will write a minimal code sample to reproduce the error so that it can be helpful for the maintainers to review and confirm the bug exists. As I encounter the issue, it won't take much time to reproduce it with a minimal code sample. But, if I don't post a reproducible code, the maintainers have to write it by understanding the issue and finding the exact related code blocks. That takes time.

## 3. What exists today
## 4. What this does differently
## 5. Success metric
## 6. Constraints
## 7. Decisions and rejected alternatives
| Decision | Chosen | Rejected | Why |
| --- | --- | --- | --- |
| Where runs happen | Personal laptop WSL2 + Docker engine with sequential runs and GitHub actions for the batch run | Oracle (ARM, but the images are x86), Docker Desktop (a second image store on a tight disk, and it behaves differently from CI), a paid VM (costs money with no measured need) | My Laptop meets the constraints suitable for the runs without spending money on external resources. The honest gap in the resources is the 16 GB RAM. I configured WSL to use 12 GB RAM.  Measured specs: x86_64, 12 threads, 9.7 GB RAM for WSL, 178 GB free disk. Using GitHub Actions for batch runs as it is free for public repos and each job gets 4 vCPU and 16 GB RAM. |
| Eval data | Borrowed from SWT-Bench Lite | Mining instances by hand | the borrowed instances from SWT-Bench Lite comes with test cases which fails before the fix and passes after. Setting and checking the environment for each instance is an expensive process. **Note**: The hand-written is miner is useful for live issue collection and is not wasted. |
| Dev set source | The 20 example dev set come from `princeton-nlp/SWE-bench_Lite` dataset and the held out set is the test instances from the same dataset, collected from HuggingFace. It contains a total of 23 dev instances and 276 test instances. | rejected to choose all the instances for the sandbox runs from the test set even though they passes the 5 golden runs and proved that their environment can be created. And the top-up is only allowed if the dev instances doesn't count to 20. Only the shortage is covered through the test set. The criteria is to let the sandbox runs the suite at the pre-fix commit for at least 70% of the 20. | by choosing test instances, we can have some leaked instances in the held out set; we will lose the leaderboard comparision as it is completely scored on the test set; It is not verified that the environment for the dev instances is reproducible and even dev gold is unverified, so I am running it myself |

## 8. The eval that judges it
* Eval set v1: 23/23 gold valid and agreeing in both the runs `gold-dev23-2` and `gold-dev23-3`. For 11 instances (pvlib ×5, pydicom ×5, pyvista-4315), both runs reused shared-cache outputs that `gold-dev23-1` wrote on the old environments. A 3rd run, `gold-dev23-cache11`, regenerated them on the pinned environments, and all 11 agreed across the 3 runs. `gold-dev23-1` doesn't count as the pins changed the environment.
* Source and revisions: 
`nmuendler/SWT-bench_Lite_bm25_27k_zsb` - revision: `2c5fc9dfb431b68aa72dd2083fc74ea9235eff20`
`princeton-nlp/SWE-bench_Lite` - revision: `6ec7bb89b9342f664a54a6e0a6ea6501d3437cc2`
* Held-out: chosen from the Lite test split at commit `6ec7bb89` minus 24 instances = 276 instances. This exactly matches the test-split of zsb at `2c5fc9df`. The 24 instances which were filtered out came from `swt_filter_lite.txt` which is a copy of `filter_cases_lite.txt` at `be12d4c`. 
* Gold validation: 
  * measured by `gold_check.py`. It reads only two run-scoped outputs per instance: 1) `pred_pre__gold` and 2) `pred_post__gold`. Both come from the same harness run: the test patch on the pre-fix code and on the code with the gold fix, respectively.
  * not "resolved" as the harness caches the gold/base output outside the `run_id`, so they can come from an older environment.
  * criteria: the gold patch applies, the suite runs at pre-fix commit. which means pytest prints a summary line, FAIL_TO_PASS tests fail before the fix and pass after, PASS_TO_PASS tests pass both times, and both gold runs should agree with each other
* Flaky: the two gold runs disagree with each other and these instances are excluded and logged. `v1` had 0 flaky, with the run counts.
* Picking the 20: (from 23 eligible instances)
  * selected with a seed: `20261204`
  * the key:  `sha256(f"{seed}:{instance_id}")` as hexdigest
  * the rule: use first 20 after sorting them by key in ascending order
  * 3 IDs among the 23 are unused (`pvlib__pvlib-python-1707`, `pydicom__pydicom-1256`, `sqlfluff__sqlfluff-2419`)
  * hash is used instead of `random.sample`, because hash value never changes unless the seed or the instance id changes and `random.sample` doesn't guarantee the same value for a seed value in different versions. Also, anyone can recompute it in any language.
  * the seed was fixed before the draw
* If fewer than 20 kept: Using instances from test set cover only the shortfall, never all the 20 instances. They are instances which are excluded for instance-side causes or flakiness. And these instances which covered the shortfall are removed from the held-out set in the same commit. For `v1`, this didn't apply as 23 eligible instances > 20 needed.
* Known limitation: The gold run ran 2 times((3 for the 11 re-run in `gold-dev23-cache11`), the SWT-bench authors ran it for 5 times. There might be instances where they failed only once in the 5 times. So, some cases which are actually flaky might pass the gate. All runs used the same images, and runs 2 and 3 ran on the same day. I didn't test whether rebuilding the images gives the same results.
* Environment failures: Environment failures should never be considered to exclude an instance. We can fix the environment and re-run. The 18 failures from the 23 instances dev set are all environment failures, logged in `kill_criteria/dev23_failures.md`. 
* Pins:
  * The cap is the earliest base-commit committer date (UTC) among all the instances that share an environment. The pin is the latest release before the cap that meets 2 criteria: 1) the environment's installer can install it for that Python, 2) it can run the harness's test command (`--no-header` needs pytest ≥ 6.0.0rc1).
  * If no release before the cap meets both criteria, we take the earliest release that does.
  * Only packages that caused a failure are pinned. A package that didn't cause a failure stays unpinned, even where its version differs. Ex: numpy is unpinned for pydicom 2.1/2.3, where the suites ran.
  * **Exceptions:** 1) astroid 2.13/2.14: the declared `setuptools~=62.6` has no `build_editable` hook (added in 64.0.0), and there's no `setup.py`, so setuptools is pinned to the last release before each instance's cap (65.5.1 for 2.13, 66.1.1 for 2.14). 2) pyvista: distro libraries (`libgl1`, `libxrender1`) come from apt, which has no date cap. apt runs over HTTPS because plain HTTP arrived corrupted.
  * Pins live in `kill_criteria/pins/dev23_pins.json`. Each entry names its failing instances, its cap and its evidence files. They are applied to SWT-bench `be12d4c` by `kill_criteria/pins/swt-bench_be12d4c_dev23-pins.patch` (harness commit `42cea99`).
  * Pins never change anything in `test_patch`, `FAIL_TO_PASS` or `PASS_TO_PASS`.
* Held-out environments: Use SWE-Bench's pre-built images for creating the environment for runs. Each image is used only after it passes one check: at the base commit, with the network off (`--network none`), pytest collects the instance's test files without an error. So far checked 1 instance: (astropy-12907, 2026-12-02). The pvlib dev image had the same numpy drift as the local build, so dev instances don't use prebuilt images.
* Agent view: 
  * allowed fields: `instance_id`, `repo`, `base_commit`, `problem_statement`, `version` and `created_at`.
  * grader-only fields: `patch`, `test_patch`, `FAIL_TO_PASS`, `PASS_TO_PASS` and `environment_setup_commit`.
  * hidden fields:
    * `text`: BM25-retrieved code that exists only in the zsb/zsp variants, not in Lite. It would contaminate the localization ablation, and live issues don't have it.
    * `hints_text`: written from the issue comments before the solution was created. It can point at the fix, and a maintainer doesn't have it when the issue arrives.
    * any future field: hidden by default; adding one to the agent view needs my approval.
  * source of truth: `AGENT_FIELDS` in `evals/load.py`
* Versioning: 
  * once committed, the version `v1` is frozen, any changes goes to `v2`. 
  * the loader `load.py` refuses a version folder that doesn't match its manifest (e.g. `v1` copied to `v2`).
  * `python -m evals.load --check v1` verifies everything.
## 9. Open questions