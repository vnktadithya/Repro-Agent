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
* Eval set v1: 23 candidates, final 20 after `gold-dev23-2` and `gold-dev23-3`. `gold-dev23-1` doesn't count as the pins changes the environment.
* Source and revisions: 
`nmuendler/SWT-bench_Lite_bm25_27k_zsb` - revision: `2c5fc9dfb431b68aa72dd2083fc74ea9235eff20`
`princeton-nlp/SWE-bench_Lite` - revision: `6ec7bb89`
* Filter: the actual test set was filtered from 300 instances to 276 instances and the dev instances remained the same
* Gold validation: the suite runs at prefix-commit which means pytest prints a summary line, FAIL_TO_PASS tests fail before the fix and pass after, PASS_TO_PASS tests pass both times, and both gold runs should agree with each other
* Flaky: the two gold runs disagree with each other and these instances are excluded and logged
* Picking the 20: the ones that passes the gold runs after the environment fixes(if any), selected with a seed. 
* If fewer than 20 kept: Using instances from test set cover only the shortfall, never all the 20 instances. They are instances which are excluded for instance-side causes or flakiness. And these iinstances which covered the shortfall are removed from the held-out set in the same commit.
* Known limitation: I am passing the gold runs only for 2 times, the SWT-bench authors ran it for 5 times. There might be instances where they failed only once in the 5 times. So, some cases which are actually flaky might pass the gate.
* Environment failures: Environment failures should never be considered to exclude an instance. We can fix the environment and re-run. The 18 failures from the 23 instances dev set are all environment failures, logged in `kill_criteria/dev23_failures.md`. 
* Pins:
  * The cap is the earliest base-commit committer date (UTC) among all the instances that share an environment. The pin is the latest release before the cap that meets 2 criteria: 1) the environment's installer can install it for that Python, 2) it can run the harness's test command (`--no-header` needs pytest ≥ 6.0.0rc1).
  * If no release before the cap meets both criteria, we take the earliest release that does.
  * Only packages that caused a failure are pinned. A package that didn't cause a failure stays unpinned, even where its version differs. Ex: numpy is unpinned for pydicom 2.1/2.3, where the suites ran.
  * **Exceptions:** 1) astroid 2.13/2.14: the declared `setuptools~=62.6` has no `build_editable` hook (added in 64.0.0), and there's no `setup.py`, so setuptools is pinned to the first version that works. 2) pyvista: distro libraries (`libgl1`, `libxrender1`) come from apt, which has no date cap. apt runs over HTTPS because plain HTTP arrived corrupted.
  * Pins live in `kill_criteria/pins/dev23_pins.json`. Each entry names its failing instances, its cap and its evidence files. They are applied to SWT-bench `be12d4c` by `kill_criteria/pins/swt-bench_be12d4c_dev23-pins.patch` (harness commit `42cea99`).
  * Pins never change anything in `test_patch`, `FAIL_TO_PASS` or `PASS_TO_PASS`.
* Held-out environments: Use SWE-Bench's pre-built images for creating the environment for runs. Each image is used only after it passes one check: at the base commit, with the network off (`--network none`), pytest collects the instance's test files without an error. So far checked 1 instance: (astropy-12907, 2026-12-02). The pvlib dev image had the same numpy drift as the local build, so dev instances don't use prebuilt images.

## 9. Open questions