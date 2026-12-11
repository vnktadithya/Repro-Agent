import subprocess
import pytest
from repro_agent.sandbox import Limits, run

def _docker_daemon_available() -> bool:
    try:
        r = subprocess.run(["docker", "info"], capture_output=True, timeout=10)
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return False
    return r.returncode == 0

pytestmark = pytest.mark.skipif(not _docker_daemon_available(), reason="docker daemon not available")

IMAGE = "python:3.12-slim"
DOCKER_LIMITS = dict(
    memory_bytes=256 * 1024 * 1024,
    pids=64,
    cpus=1.0,
    timeout_s=30.0,
    output_cap_bytes=64 * 1024,
)
exit_codes_for_passthrough = [0, 1, 3, 42]

CASES = {
    "mem_pid1": ["python", "-c", "b = bytearray(512 * 1024 * 1024)"],
    "mem_child": ["sh", "-c", "python -c 'b = bytearray(512 * 1024 * 1024)'; echo exit=$?"],
    "network": ["python", "-c", "import socket; socket.create_connection(('1.1.1.1', 53), timeout=3)"],
    "pids": ["sh", "-c", "for i in $(seq 100); do sleep 2 & done; wait; echo finished"]
}


@pytest.fixture(autouse=True)            # wraps every test in this file automatically
def no_leftover_containers():
    yield                                # the test itself runs at this point
    leftover = subprocess.run(           # after the test: ask Docker for containers
        ["docker", "ps", "-a",           # -a: stopped ones too, not just running
         "--filter", "label=repro-agent=1",   # only containers made by your sandbox
         "-q"],                          # print IDs only, one per line
        capture_output=True, text=True, timeout=30,
    ).stdout.split()                     # "" -> [], "a1\nb2\n" -> ["a1", "b2"]
    assert leftover == [], f"containers left behind after this test: {leftover}"


@pytest.mark.parametrize("code", exit_codes_for_passthrough)
def test_exit_code_passes_through_from_container(code):
    result = run(IMAGE, ["sh", "-c", f"exit {code}"], Limits(**DOCKER_LIMITS))
    assert result.exit_code == code, f"expected exit code {code}, got {result.exit_code!r}"
    assert not result.timed_out, f"exit {code} reported as a timeout"


def test_stdout_and_stderr_are_merged_into_output():
    result = run(IMAGE, ["sh", "-c", "echo out; echo err >&2"], Limits(**DOCKER_LIMITS))
    assert b"out\n" in result.output, f"stdout missing from output: {result.output!r}"
    assert b"err\n" in result.output, f"stderr missing from output: {result.output!r}"


def test_stdin_reaches_container_byte_for_byte():
    stdin = b"abc\x00\xff"
    result = run(IMAGE, ["cat"], Limits(**DOCKER_LIMITS), stdin_bytes=stdin)
    assert result.output == stdin, f"cat echoed {result.output!r}, expected {stdin!r}"


def test_unread_stdin_does_not_hang_the_run():
    result = run(IMAGE, ["true"], Limits(**DOCKER_LIMITS), stdin_bytes=b"x" * 1_000_000)
    assert result.exit_code == 0, f"expected exit 0, got {result.exit_code!r}"
    assert not result.timed_out, "1 MB of unread stdin blocked the run until the deadline"
    assert result.duration_s < 15, f"run took {result.duration_s:.1f} s"


def test_container_runs_as_uid_1000():
    result = run(IMAGE, ["id", "-u"], Limits(**DOCKER_LIMITS))
    assert result.output == b"1000\n", f"expected uid 1000, got {result.output!r}"


def test_huge_output_is_capped_and_fully_drained():
    result = run(IMAGE, ["sh", "-c", "head -c 1000000 /dev/zero"], Limits(**DOCKER_LIMITS))
    assert result.output_bytes_total == 1_000_000, f"counted {result.output_bytes_total} bytes, expected 1000000"
    assert result.truncated, "1 MB of output with a 64 KiB cap was not truncated"
    assert not result.timed_out, "large output stalled the container until the deadline"


def test_deadline_kills_a_hung_container():
    limits = Limits(**{**DOCKER_LIMITS, "timeout_s": 2.0})
    result = run(IMAGE, ["sleep", "60"], limits)
    assert result.timed_out, f"sleep 60 with a 2 s deadline was not reported as timed out (exit {result.exit_code!r})"
    assert result.duration_s < 15, f"deadline of 2 s took {result.duration_s:.1f} s to enforce"

def test_memory_kill_of_pid1_exits_137_without_timeout():
    # OOMKilled was true in 9 of 10 identical PID-1 kills (Dec 11, Docker 29.10.1, cgroup v2),
    # so only the stable facts are asserted: exit 137, no timeout, inspect succeeded.
    res = run(IMAGE, CASES['mem_pid1'], Limits(**DOCKER_LIMITS))
    assert res.exit_code == 137, f"memory kill of PID 1 should exit 137, got {res.exit_code!r}"
    assert res.timed_out is False, f"memory kill reported as a timeout after {res.duration_s:.1f} s"
    assert res.oom_killed is not None, f"inspect failed: {res.errors!r}"

def test_memory_kill_of_child_exits_0_and_hides_the_kill():
    # sh survives its child's memory kill and exits 0, so the exit code hides the kill.
    # OOMKilled was true in 10 of 10 runs here (Dec 11) but missed 1 of 10 PID-1 kills, so it is not asserted.
    res = run(IMAGE, CASES['mem_child'], Limits(**DOCKER_LIMITS))
    assert res.exit_code == 0, f"sh should survive its child's kill and exit 0, got {res.exit_code!r}"
    assert b"exit=137" in res.output, f"the child was not SIGKILLed: {res.output!r}"
    assert res.oom_killed is not None, f"inspect failed: {res.errors!r}"

def test_network_connect_fails_as_unreachable():
    # --network none leaves only loopback, so a connect to a public IP fails at once (Errno 101).
    res = run(IMAGE, CASES['network'], Limits(**DOCKER_LIMITS))
    assert res.exit_code == 1, f"expected exit 1 from the OSError, got {res.exit_code!r}: {res.output[-200:]!r}"
    assert b"Network is unreachable" in res.output, f"connect did not fail as unreachable: {res.output[-200:]!r}"

def test_pids_limit_stops_process_spawning():
    # The 64-process limit makes fork fail fast; the run must end on its own, not at the deadline.
    res = run(IMAGE, CASES['pids'], Limits(**dict(DOCKER_LIMITS, timeout_s=15.0)))
    assert res.timed_out is False, "the spawn loop ran into the deadline instead of hitting the pids limit"
    assert b"Cannot fork" in res.output, f"no fork failure in output: {res.output[-200:]!r}"