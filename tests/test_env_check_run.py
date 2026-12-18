from pathlib import Path

import pytest

from repro_agent.sandbox import RunResult
from repro_agent.env_check import classify_env_check
from evals.env_check_run import verdict_row, error_row, summarize, ROW_KEYS, LIMITS

OUT = Path("tests/fixtures/pytest_outputs/sandbox_1343_envcheck.out").read_bytes()
OK = RunResult(image="repro/m:e-i", limits=LIMITS, container_name="c1", exit_code=0, timed_out=False,
               oom_killed=False, duration_s=2.5, output=OUT, output_bytes_total=len(OUT),
               truncated=False, errors=())
TIMEOUT = RunResult(image="repro/t:e-i", limits=LIMITS, container_name="c2", exit_code=None, timed_out=True,
                    oom_killed=None, duration_s=900.0, output=b"partial", output_bytes_total=20_000_000,
                    truncated=True, errors=("docker kill timed out",))

def test_verdict_row_passed():
    verdict = classify_env_check(OK)
    row = verdict_row("m-1", "o/m", "repro/m:e-i", "sha256:aa", ["tests/test_x.py"], OK, verdict, "stamp/m-1.out")
    assert tuple(row) == ROW_KEYS
    assert row["passed"] is True and row["bucket"] == "passed"
    assert row["counts"]["passed"] == 24
    assert row["output_file"] == "stamp/m-1.out"

def test_verdict_row_timeout():
    verdict = classify_env_check(TIMEOUT)
    row = verdict_row("m-1", "o/m", "repro/m:e-i", "sha256:aa", ("tests/test_x.py",), TIMEOUT, verdict, "stamp/m-1.out")
    assert tuple(row) == ROW_KEYS
    assert row["counts"] is None
    assert row["targets"] == ["tests/test_x.py"]
    assert row["errors"] == ["docker kill timed out"]
    assert row["flags"] == ["truncated"]

def test_error_row():
    row = error_row("m-1", "o/m", KeyError("x"))
    assert tuple(row) == ROW_KEYS
    assert row["passed"] is False
    assert row["reason"] == "KeyError: 'x'"
    assert row["counts"] is None
    assert row["bucket"] == "exception"
    assert row["label"] == "harness"

def test_summarize_mixed():
    ok_verdict = classify_env_check(OK)
    passed_row = verdict_row("p-1", "o/m", "repro/m:e-i", "sha256:aa", ["tests/test_x.py"], OK, ok_verdict, "stamp/m-1.out")
    timeout_verdict = classify_env_check(TIMEOUT)
    timeout_row = verdict_row("t-1", "o/m", "repro/m:e-i", "sha256:aa", ("tests/test_x.py",), TIMEOUT, timeout_verdict, "stamp/m-1.out")
    err_row = error_row("e-1", "o/m", KeyError("x"))
    summary = summarize([passed_row, timeout_row, err_row], 3)
    assert summary["total"] == 3
    assert summary["passed"] == 1
    assert summary["share"] == pytest.approx(1/3)
    assert summary["by_bucket"] == {"passed": 1, "timeout": 1, "exception": 1}
    assert summary["by_label"] == {"environment": 1, "harness": 1}
    assert summary["by_flag"] == {"truncated": 1}
    assert summary["docker_errors"] == [{"instance_id": "t-1", "error": "docker kill timed out"}]
    assert summary["duration_s"] == 902.5

@pytest.mark.parametrize("n_rows, total", [(4, 5), (5, 4), (0, 0)])
def test_summarize_bad_total(n_rows, total):
    rows = [error_row("e", "o/e", KeyError("x"))] * n_rows
    with pytest.raises(ValueError):
        summarize(rows, total)
