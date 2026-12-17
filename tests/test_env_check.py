from importlib.util import resolve_name
import pytest
from pathlib import Path
from repro_agent.sandbox import RunResult, Limits, _truncation_marker
from repro_agent.runspec import EXIT_CODES
from repro_agent.env_check import classify_env_check

FIXTURES = Path(__file__).parent / "fixtures" / "pytest_outputs"
LIMITS = Limits(memory_bytes=4 * 2**30, pids=512, cpus=2.0, timeout_s=900.0, output_cap_bytes=8 * 2**20)


def make_result(exit_code, output=b"", timed_out=False, oom_killed=False, truncated=False, errors=()):
    return RunResult(image="img", limits=LIMITS, container_name="c", exit_code=exit_code,
                     timed_out=timed_out, oom_killed=oom_killed, duration_s=1.0, output=output,
                     output_bytes_total=len(output), truncated=truncated, errors=errors)


# ---- paths that never reach the parser: passed is False and report is None in every row
# (id, RunResult, bucket, label, text the reason contains, flags)
NOT_PARSED_CASES = [
    ("timeout", make_result(137, timed_out=True), "timeout", "environment", "900.0s", ()),
    ("timeout_with_oom", make_result(137, timed_out=True, oom_killed=True), "timeout", "environment", "900.0s", ("oom_during_timeout",)),
    ("oom_exit_0", make_result(0, oom_killed=True), "memory_kill", "environment", "0", ()),
    ("oom_exit_137", make_result(137, oom_killed=True), "memory_kill", "environment", "137", ()),
    ("never_started", make_result(None, oom_killed=None, errors=("inspect: no such container",)), "never_started", "harness", "inspect: no such container", ()),
    ("never_started_no_errors", make_result(None, oom_killed=None), "never_started", "harness", "no errors recorded", ()),
    ("sigkill_no_oom", make_result(137), "unattributed_sigkill", "harness", "SIGKILL", ()),
    ("sigkill_oom_unknown", make_result(137, oom_killed=None), "unattributed_sigkill", "harness", "SIGKILL", ()),
    *[(f"guard_{code}", make_result(code), "guard_10__13", "environment", EXIT_CODES[code], ()) for code in (10, 11, 12, 13)],
    ("pytest_2", make_result(2), "pytest_2_3", "environment", "collection or import error", ()),
    ("pytest_3", make_result(3), "pytest_2_3", "environment", "internal error", ()),
    ("pytest_4", make_result(4), "pytest_4_5", "harness", "bad argument", ()),
    ("pytest_5", make_result(5), "pytest_4_5", "harness", "no tests collected", ()),
    ("unknown_127", make_result(127), "unknown", "harness", "127", ()),
    ("unknown_139", make_result(139), "unknown", "harness", "139", ()),
]

# ---- outputs for the exit 0/1 paths
OUT_1343 = (FIXTURES / "sandbox_1343_envcheck.out").read_bytes()   # exit 0, 24 passed
OUT_901 = (FIXTURES / "sandbox_901_envcheck.out").read_bytes()     # exit 1, 1168 passed, 1 failed, 6 errors

_lines = OUT_1343.split(b"\n")
_header = next(i for i, line in enumerate(_lines) if b"short test summary info" in line)
_first_passed = next(i for i in range(_header + 1, len(_lines)) if _lines[i].startswith(b"PASSED "))
OUT_1343_ONE_PASSED_MISSING = b"\n".join(_lines[:_first_passed] + _lines[_first_passed + 1:])

# cut the way the sandbox cuts: head + marker + tail; the header is lost, the summary line survives
OUT_901_CUT = OUT_901[:2000] + _truncation_marker(len(OUT_901) - 6000) + OUT_901[-4000:]

ALL_SKIPPED = b"""============================= test session starts ==============================
collected 2 items

t/test_a.py ss                                                           [100%]

=========================== short test summary info ============================
SKIPPED [2] t/test_a.py:3: needs numpy
============================== 2 skipped in 0.01s ==============================
"""
ALL_FAILED = b"""============================= test session starts ==============================
collected 2 items

t/test_a.py FF                                                           [100%]

=========================== short test summary info ============================
FAILED t/test_a.py::test_one - assert 1 == 2
FAILED t/test_a.py::test_two - assert 3 == 4
============================== 2 failed in 0.05s ===============================
"""
NOT_UTF8 = ALL_FAILED.replace(b"assert 1 == 2", b"assert '\xff' == 2")
NO_PYTEST = b"/opt/miniconda3/envs/testbed/bin/python: No module named pytest\n"
ONE_PASSED_ONE_FAILED = b"""=========================== short test summary info ============================
PASSED t/test_a.py::test_one
FAILED t/test_a.py::test_two - assert 3 == 4
========================= 1 failed, 1 passed in 0.01s ==========================
"""
UNKNOWN_WORD = b"""=========================== short test summary info ============================
PASSED t/test_a.py::test_one
=================== 1 passed, 1 rerun in 0.10s ===================
"""

# (id, RunResult, passed, bucket, label, text the reason contains, flags, counts["passed"] or None)
# counts["passed"] is None when the verdict has no report or the report has no counts
PARSED_CASES = [
    ("1343_real", make_result(0, OUT_1343), True, "passed", None, "24", (), 24),
    ("901_real", make_result(1, OUT_901), True, "passed", None, "1168", (), 1168),
    ("1343_one_passed_missing", make_result(0, OUT_1343_ONE_PASSED_MISSING), True, "passed", None, "24", ("passed_count_mismatch",), 24),
    ("901_truncated", make_result(1, OUT_901_CUT, truncated=True), True, "passed", None, "1168", ("truncated", "passed_count_mismatch"), 1168),
    ("exit_1_one_passed", make_result(1, ONE_PASSED_ONE_FAILED), True, "passed", None, "1", (), 1),
    ("exit_0_all_skipped", make_result(0, ALL_SKIPPED), False, "0_passed", "environment", "all skipped", (), 0),
    ("exit_1_all_failed", make_result(1, ALL_FAILED), False, "0_passed", "environment", "0 passed", (), 0),
    ("exit_1_not_utf8", make_result(1, NOT_UTF8), False, "0_passed", "environment", "0 passed", (), 0),
    ("exit_1_no_pytest", make_result(1, NO_PYTEST), False, "no_summary", "harness", "no pytest summary line", (), None),
    ("exit_0_empty_output", make_result(0, b""), False, "no_summary", "harness", "no pytest summary line", (), None),
    ("exit_1_unknown_word", make_result(1, UNKNOWN_WORD), False, "parser_error", "harness", "rerun", (), None),
]

@pytest.mark.parametrize("case_id, result, bucket, label, text_in_reason, flags", NOT_PARSED_CASES, ids = [c[0] for c in NOT_PARSED_CASES])
def test_not_parsed_cases_gives_expected_results(case_id, result, bucket, label, text_in_reason, flags):
    verdict = classify_env_check(result)
    assert verdict.passed is False
    assert verdict.bucket == bucket
    assert verdict.label == label
    assert text_in_reason in verdict.reason
    assert verdict.flags == flags
    assert verdict.report is None

@pytest.mark.parametrize("case_id, result, passed, bucket, label, text_in_reason, flags, passed_count", PARSED_CASES, ids = [c[0] for c in PARSED_CASES])
def test_parsed_cases_gives_expected_results(case_id, result, passed, bucket, label, text_in_reason, flags, passed_count):
    verdict = classify_env_check(result)
    assert verdict.passed == passed
    assert verdict.bucket == bucket
    assert verdict.label == label
    assert text_in_reason in verdict.reason
    assert verdict.flags == flags
    if bucket == "parser_error":
        assert verdict.report is None
    else:
        assert verdict.report is not None
        actual_passed_count = verdict.report.counts.get("passed", 0) if verdict.report.counts is not None else None
        assert actual_passed_count == passed_count
