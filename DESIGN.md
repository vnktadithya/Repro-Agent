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
| Eval data | Borrowed from SWT-Bench Lite | Mining instances by hand | the borrowed instances from SWT-Bench Lite comes with test cases which fails before the fix and passes after and with prebuilt environments. Setting and checking the environment for each instance is an expensive process. **Note**: The hand-written is miner is useful for live issue collection and is not wasted. |
| Dev set source | The 20 example dev set come from `princeton-nlp/SWE-bench_Lite` dataset and the held out set is the test instances from the same dataset, collected from HuggingFace. It contains a total of 23 dev instances and 276 test instances. | rejected to choose the instances for the sandbox runs from the test set even though they passes the 5 golden runs and proved that their environment can be created. The criteria is to let the sandbox runs the suite at the pre-fix commit for at least 70% of the 20. | by choosing test instances, we can have some leaked instances in the held out set; we will lose the leaderboard comparision as it is completely scored on the test set; It is not verified that the environment for the dev instances is reproducible and even dev gold is unverified, so I am running it myself |

## 8. The eval that judges it
* Eval set v1: 23 candidates, final 20 after `gold-dev23-2`
* Source and revisions: 
`nmuendler/SWT-bench_Lite_bm25_27k_zsb` - revision: `2c5fc9dfb431b68aa72dd2083fc74ea9235eff20`
`princeton-nlp/SWE-bench_Lite` - revision: `be12d4c`
* Filter: the actual test set was filtered from 300 instances to 276 instances and the dev instances remained the same
* Gold validation: 2 gold runs on the dev instances. Both the runs should run with no test case failures
* Flaky: the two gold runs disagree with each other and these instances are excluded and logged
* Picking the 20: the ones whose environment is reproducible and passes the 2 gold runs anf selected with a seed value 
* If fewer than 20 kept: the 20 instances are selected from the test instances with a seed value and removed from held out. Note the `k` repositories from which the 20 instances are recieved.
* Known limitation: I am passing the gold runs only for 2 times, the SWT-bench authors ran it for 5 times. There might be instances where they failed only once in the 5 times. So, some cases which are actually flaky might pass the gate.

## 9. Open questions