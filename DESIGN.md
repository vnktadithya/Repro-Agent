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

## 8. The eval that judges it
## 9. Open questions