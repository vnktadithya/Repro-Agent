import shutil
import subprocess
import pytest
from repro_agent.sandbox import Limits, run

pytestmark = pytest.mark.skipif(shutil.which("docker") is None, reason="docker not installed")

IMAGE = "python:3.12-slim"
DOCKER_LIMITS = dict(
    memory_bytes=256 * 1024 * 1024,
    pids=64,
    cpus=1.0,
    timeout_s=30.0,
    output_cap_bytes=64 * 1024,
)
exit_codes_for_passthrough = [0, 1, 3, 42]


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