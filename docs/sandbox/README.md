# Sandbox isolation: controls tested by hand (Dec 1, 2026)
The repro agent runs test code written against untrusted GitHub issues. Before building the sandbox, each container control was tested to confirm it holds and the host stays unaffected.
Host: WSL2 + Docker Engine 29.10.1, cgroup v2. Image: python:3.12-slim. Logs: [logs/](logs/).

### Namespaces vs cgroups
* A container is an ordinary Linux process. There is no second kernel; every container makes system calls into the one host kernel.
* Namespaces control what a process can SEE: its own view of processes (PID), filesystem (mount), and network interfaces (network). The host still sees everything — `sleep 300` was PID 1 inside the container and PID 1945 on the host, running as host root (UID 0).
* cgroups LIMIT and COUNT what a process can USE: memory, CPU time, number of processes (pids), disk I/O speed. They do not reserve anything, and they do not cap disk space. A limit is just a file the kernel enforces: memory.max read `max` with no flag and `268435456` with `--memory 256m`.
* Because the kernel is shared, a kernel bug defeats both. That is why non-root, dropped capabilities, no secrets, and no host mounts are separate layers.

### Control 1 — network off (`--network none`) — 01_network.log
* A namespace control: a new network namespace with only loopback (`lo`) and no route out.
* Evidence: default network reached PyPI (200); with `--network none` only `lo` exists; by hostname → `Errno -3, Temporary failure in name resolution`; by raw IP → `Errno 101, Network is unreachable`.
* Errno -3 = the name lookup got no answer. Two possible causes: no network (sandbox) or broken DNS on a host with the network on. Errno 101 = the code had an IP but no route exists.
* Network split: installs need PyPI at image build time; tests run with the network off.
* Harness rule: on a live issue there is no post-fix commit, so "my test fails" is the only evidence. A failure counts as a reproduction only if it is the failure the issue describes (assertion, the reported exception). Network errors, ImportError, fixture errors → "environment failure, not reproduced". The harness tells the agent the network is off so it mocks the call.

### Control 2 — fork bomb (`--pids-limit 64`) — 02_forkbomb.log
* A fork bomb copies itself and every copy copies itself: 1, 2, 4, 8… Every process, inside or outside a container, comes from the one kernel process table (host pid_max = 4,194,304). Without a limit the bomb fills that table and nothing on the host can start a process.
* `--pids-limit 64` writes pids.max. At 64 the kernel refuses fork with `Errno 11, Resource temporarily unavailable`. The cap limits this container's share of the shared pool to 64 slots.
* Evidence: pids=64; `docker exec` failed (`procReady not received`) — even Docker could not add a process; host ran normally (103 processes, which includes the 64 — the host sees them); 64 Python processes used 27.67 MiB because forked children share pages copy-on-write.
* Threads count against the pids limit too. A real suite with thread pools or pytest-xdist can hit a low limit and fail with "can't start new thread" — a wrong-reason failure. Set the limit from the measured peak of real suite runs.

### Control 3 — memory hog (`--memory 256m --memory-swap 256m`) — 03_memory.log
* `--memory` is a ceiling, not a reservation. Over it, the kernel reclaims first, then the OOM killer sends SIGKILL to a process in the cgroup. SIGKILL cannot be caught: no MemoryError, no traceback, exit code 137 (128 + 9).
* Swap trap: by default Docker lets a container swap up to its memory limit on top of it, so a hog crawls through swap instead of dying. `--memory-swap` equal to `--memory` means zero swap.
* Evidence: counted to 250 MB, then stopped with no traceback; exit 137; OOMKilled=true; host used memory 758 → 760 MB, swap 0.
* Harness rule: exit 137 / OOMKilled = resource failure, never "failed at pre-fix commit".
  * The repo's own suite (gold or base tests) hits OOM → the repo genuinely needs more. I raise that repo's limit in config from a measured peak and log it in BUILDLOG.md.
  * The agent's test hits OOM while the suite stays under → the agent's test is the problem. Record it as a failed attempt with reason OOM; never retry with more memory.
* Policy lives in config. The code under test never decides its own limits.

### Control 4 — infinite loop, timeout from outside — 04_timeout.log
* A timeout inside the container runs beside the untrusted code: the code can catch or ignore its signal or kill it (same root, same PID namespace), and at a full pids limit the timer cannot even start a process. The deadline must live on the host.
* `pytest-timeout` only times individual tests, so a hang in import, test collection or conftest.py sits outside it.
* Evidence: host deadline fired (`timeout 10 docker wait` → 124); loop held one core at 99.69% (`--cpus 1`); `docker stop` sent SIGTERM and the code ignored it ("got SIGTERM, ignoring it"); SIGKILL 3 s later worked (137). Elapsed 15 s, not 13 — `docker stats --no-stream` spends about 2 s sampling CPU.
* Harness rule: on deadline, `docker kill` (SIGKILL) directly — not `docker stop` with its 10 s grace period.

### Non-root and dropped capabilities — 05_user_caps.log
* Root in a container is UID 0 on the host kernel. If code escapes, it lands on the host as the user it ran as.
* File access is decided by UID + the file's permission bits. Capabilities are something else: root's special powers split into separate units (chown, net_raw, sys_admin, dac_override = ignore permission bits…). Docker keeps 14 by default.
* Evidence:
  * A — default: uid=0, 14 caps; root wrote to /etc.
  * B — `--user 1000:1000`: uid=1000, 0 caps; /etc write → Permission denied.
  * C — root with `--cap-drop ALL`: uid=0, 0 caps; chown blocked, but root still wrote to /etc — root owns those files and writing your own files needs no capability.
* Lesson from C: dropping caps alone still leaves root owning everything in the image. Use non-root AND `--cap-drop ALL` AND `--security-opt no-new-privileges` (blocks setuid programs like su/sudo from raising privilege).
* Running as root also changes test results: root ignores permission bits (dac_override), so a test expecting PermissionError on an unreadable file fails as root. The user is part of the test environment, like the Python version.

### The SWT-Bench harness is not a sandbox (logic-star-ai/swt-bench @ be12d4c)
* Containers are created with only `user` and `nano_cpus` (docker_build.py:730–743): tests run as root, network on, no memory or pids limit. None of the four controls exist in it.
* /testbed is chmod -R 777 at image build (exec_spec.py:204), so a non-root user can write it. Only old matplotlib versions run tests as non-root (constants.py:443).
* Consequence: the same gold test can resolve in the harness and fail in my sandbox. Rule: before scoring any agent, run the gold test patches (the human-written tests from the real fix PR) through MY sandbox. Every instance where gold does not resolve is a sandbox difference (network, user, limit) to classify — never an agent failure. This gold run also measures the project's go/no-go check: the test suite must run at the pre-fix commit for at least 70% of the 20 dev instances.