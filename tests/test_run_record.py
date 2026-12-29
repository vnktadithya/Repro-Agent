from pathlib import Path
import pytest
from repro_agent.pytest_results import FailureRecord, PytestReport
from repro_agent.run_record import read_run
from repro_agent.runspec import EXIT_CODES, PATCH_EXIT_CODES
from repro_agent.sandbox import RunResult, Limits

FIXTURES = Path(__file__).parent / "fixtures" / "pytest_outputs"
LIMITS = Limits(memory_bytes=4 * 2**30, pids=512, cpus=2.0, timeout_s=900.0, output_cap_bytes=8 * 2**20)
MARKER = "marker-1a2b3c"
SIDES = ["agent", "base"]


def make_result(exit_code, output=b"", timed_out=False, oom_killed=False, truncated=False, errors=()):
    return RunResult(image="img", limits=LIMITS, container_name="c", exit_code=exit_code,
                     timed_out=timed_out, oom_killed=oom_killed, duration_s=1.0, output=output,
                     output_bytes_total=len(output), truncated=truncated, errors=errors)


def with_xml(text, xml=b""):
    return text + f"\n{MARKER}\n".encode() + xml


# ---- pytest texts
OUT_1343 = (FIXTURES / "sandbox_1343_envcheck.out").read_bytes()   # a real complete run, 24 passed

CUT_OFF = b"""============================= test session starts ==============================
collected 2 items

t/test_a.py ."""
ONE_PASSED = b"""=========================== short test summary info ============================
PASSED t/test_a.py::test_one
============================== 1 passed in 0.01s ===============================
"""
ONE_FAILED = b"""=========================== short test summary info ============================
FAILED t/test_a.py::test_one - assert 1 == 2
============================== 1 failed in 0.05s ===============================
"""
ONE_ERROR = b"""=========================== short test summary info ============================
ERROR t/test_a.py::test_one - KeyError: 'k'
=============================== 1 error in 0.05s ===============================
"""
ONE_COLLECTION_ERROR = b"""=========================== short test summary info ============================
ERROR t/test_a.py
!!!!!!!!!!!!!!!!!!!! Interrupted: 1 error during collection !!!!!!!!!!!!!!!!!!!!
=============================== 1 error in 0.05s ===============================
"""
NO_TESTS_RAN = b"============================ no tests ran in 0.01s =============================\n"
FILE_NOT_FOUND = NO_TESTS_RAN + b"ERROR: file or directory not found: t/test_a.py\n"
USAGE_ERROR = b"ERROR: usage: __main__.py [options] [file_or_dir] [file_or_dir] [...]\n"
UNKNOWN_WORD = b"""=========================== short test summary info ============================
PASSED t/test_a.py::test_one
========================= 1 passed, 1 rerun in 0.10s ==========================
"""
NOT_UTF8 = ONE_FAILED.replace(b"assert 1 == 2", b"assert '\xff' == 2")

# ---- XML reports
XML_EMPTY = b'<?xml version="1.0" encoding="utf-8"?><testsuites><testsuite name="pytest" /></testsuites>'
XML_PASSED = (
    b'<?xml version="1.0" encoding="utf-8"?><testsuites><testsuite name="pytest">'
    b'<testcase classname="t.test_a" name="test_one" /></testsuite></testsuites>'
)
XML_FAILED = (
    b'<?xml version="1.0" encoding="utf-8"?><testsuites><testsuite name="pytest">'
    b'<testcase classname="t.test_a" name="test_one">'
    b'<failure message="assert 1 == 2">E   assert 1 == 2</failure>'
    b'</testcase></testsuite></testsuites>'
)
XML_ERROR = (
    b'<?xml version="1.0" encoding="utf-8"?><testsuites><testsuite name="pytest">'
    b'<testcase classname="t.test_a" name="test_one">'
    b'<error message="failed on setup with &quot;KeyError: \'k\'&quot;">E   KeyError: \'k\'</error>'
    b'</testcase></testsuite></testsuites>'
)
XML_COLLECTION_ERROR = (
    b'<?xml version="1.0" encoding="utf-8"?><testsuites><testsuite name="pytest">'
    b'<testcase classname="" name="t.test_a">'
    b'<error message="collection failure">E   KeyError: \'k\'</error>'
    b'</testcase></testsuite></testsuites>'
)
XML_CUT = XML_FAILED[:len(XML_FAILED) // 2]
# A newline inside an XML attribute is written as &#10;, so only the element's text
# puts the fake summary on a line of its own in the raw output.
XML_FAKE_SUMMARY = (
    b'<?xml version="1.0" encoding="utf-8"?><testsuites><testsuite name="pytest">'
    b'<testcase classname="t.test_a" name="test_one">'
    b'<failure message="boom&#10;=== 99 passed in 0.10s ===">boom\n=== 99 passed in 0.10s ===\n</failure>'
    b'</testcase></testsuite></testsuites>'
)

# ---- expected reports and failures
REPORT_PASSED = PytestReport(results=(("PASSED", "t/test_a.py::test_one"),), skipped=(), counts={"passed": 1})
REPORT_FAILED = PytestReport(results=(("FAILED", "t/test_a.py::test_one"),), skipped=(), counts={"failed": 1})
REPORT_ERROR = PytestReport(results=(("ERROR", "t/test_a.py::test_one"),), skipped=(), counts={"error": 1})
REPORT_COLLECTION_ERROR = PytestReport(results=(("ERROR", "t/test_a.py"),), skipped=(), counts={"error": 1})
REPORT_NO_TESTS = PytestReport(results=(), skipped=(), counts={})

FAILED = (FailureRecord(classname="t.test_a", name="test_one", phase="call",
                        message="assert 1 == 2", traceback="E   assert 1 == 2"),)
SETUP_ERROR = (FailureRecord(classname="t.test_a", name="test_one", phase="setup",
                             message="failed on setup with \"KeyError: 'k'\"", traceback="E   KeyError: 'k'"),)
COLLECTION_ERROR = (FailureRecord(classname="", name="t.test_a", phase="collection",
                                  message="collection failure", traceback="E   KeyError: 'k'"),)
FAKE_SUMMARY = (FailureRecord(classname="t.test_a", name="test_one", phase="call",
                              message="boom\n=== 99 passed in 0.10s ===",
                              traceback="boom\n=== 99 passed in 0.10s ===\n"),)

# ---- labelled on both sides; on the base side the blame is always "harness"
# (id, RunResult, reason, blame on the agent side)
LABELLED_CASES = [
    ("timeout_with_oom", make_result(137, CUT_OFF, timed_out=True, oom_killed=True), "timeout", "unclear"),
    ("oom_exit_0", make_result(0, with_xml(ONE_PASSED, XML_PASSED), oom_killed=True), "memory kill", "unclear"),
    ("never_started", make_result(None, oom_killed=None, errors=("inspect: no such container",)), "never started", "harness"),
    ("truncated", make_result(0, with_xml(OUT_1343, XML_PASSED), truncated=True), "output truncated", "harness"),
    *[(f"guard_{code}", make_result(code, b"setup output\n"), EXIT_CODES[code], "harness") for code in (10, 11, 12, 13)],
    ("gold_patch", make_result(14, b"error: unrecognized input\n"), PATCH_EXIT_CODES[14], "harness"),
    ("test_patch", make_result(15, b"error: unrecognized input\n"), PATCH_EXIT_CODES[15], "agent"),
    ("exit_137_no_marker", make_result(137, CUT_OFF), "stopped early", "unclear"),
    ("exit_12_with_marker", make_result(12, with_xml(CUT_OFF)), "no summary line", "unclear"),
    ("exit_4_no_summary", make_result(4, with_xml(USAGE_ERROR)), "no summary line", "unclear"),
    ("unknown_word", make_result(0, with_xml(UNKNOWN_WORD, XML_PASSED)), "unreadable summary", "unclear"),
    ("exit_3", make_result(3, with_xml(ONE_PASSED, XML_PASSED)), "pytest internal error", "unclear"),
    ("exit_77", make_result(77, with_xml(ONE_PASSED, XML_PASSED)), "unexpected exit code", "unclear"),
]

EXIT_4_NO_TESTS = make_result(4, with_xml(FILE_NOT_FOUND, XML_EMPTY))

# ---- graded on both sides
# (id, RunResult, report, failures, flags)
GRADED_CASES = [
    ("exit_0_passed", make_result(0, with_xml(ONE_PASSED, XML_PASSED)), REPORT_PASSED, (), ()),
    ("exit_1_failed", make_result(1, with_xml(ONE_FAILED, XML_FAILED)), REPORT_FAILED, FAILED, ()),
    ("exit_2_collection_error", make_result(2, with_xml(ONE_COLLECTION_ERROR, XML_COLLECTION_ERROR)), REPORT_COLLECTION_ERROR, COLLECTION_ERROR, ()),
    ("exit_5_no_tests", make_result(5, with_xml(NO_TESTS_RAN, XML_EMPTY)), REPORT_NO_TESTS, (), ()),
    ("exit_1_only_error", make_result(1, with_xml(ONE_ERROR, XML_ERROR)), REPORT_ERROR, SETUP_ERROR, ()),
    ("exit_0_failed", make_result(0, with_xml(ONE_FAILED, XML_FAILED)), REPORT_FAILED, FAILED, ("exit_code_mismatch",)),
    ("exit_0_error", make_result(0, with_xml(ONE_ERROR, XML_ERROR)), REPORT_ERROR, SETUP_ERROR, ("exit_code_mismatch",)),
    ("exit_1_only_passed", make_result(1, with_xml(ONE_PASSED, XML_PASSED)), REPORT_PASSED, (), ("exit_code_mismatch",)),
    ("xml_cut", make_result(1, with_xml(ONE_FAILED, XML_CUT)), REPORT_FAILED, None, ("xml_unreadable",)),
    ("fake_summary_in_xml", make_result(1, with_xml(ONE_FAILED, XML_FAKE_SUMMARY)), REPORT_FAILED, FAKE_SUMMARY, ()),
    ("not_utf8", make_result(1, with_xml(NOT_UTF8, XML_FAILED)), REPORT_FAILED, FAILED, ()),
]


def check_labelled(record, reason, blame):
    assert record.graded is False
    assert record.reason == reason
    assert record.blame == blame
    assert record.report is None
    assert record.failures is None
    assert record.flags == ()


def check_graded(record, report, failures, flags):
    assert record.graded is True
    assert record.reason is None
    assert record.blame is None
    assert record.report == report
    assert record.failures == failures
    assert record.flags == flags   # a list never equals a tuple, so this checks the type too


@pytest.mark.parametrize("side", SIDES)
@pytest.mark.parametrize("case_id, result, reason, agent_blame", LABELLED_CASES, ids=[c[0] for c in LABELLED_CASES])
def test_labelled_cases_give_expected_record(case_id, result, reason, agent_blame, side):
    blame = "harness" if side == "base" else agent_blame
    check_labelled(read_run(result, MARKER, side), reason, blame)


def test_exit_4_no_tests_ran_is_labelled_on_the_agent_side():
    check_labelled(read_run(EXIT_4_NO_TESTS, MARKER, "agent"), "target file not usable", "agent")


def test_exit_4_no_tests_ran_is_graded_on_the_base_side():
    check_graded(read_run(EXIT_4_NO_TESTS, MARKER, "base"), REPORT_NO_TESTS, (), ())


@pytest.mark.parametrize("side", SIDES)
@pytest.mark.parametrize("case_id, result, report, failures, flags", GRADED_CASES, ids=[c[0] for c in GRADED_CASES])
def test_graded_cases_give_expected_record(case_id, result, report, failures, flags, side):
    check_graded(read_run(result, MARKER, side), report, failures, flags)


def test_unknown_side_raises():
    with pytest.raises(ValueError):
        read_run(make_result(0, with_xml(ONE_PASSED, XML_PASSED)), MARKER, "x")
