from dataclasses import field
import pytest
import re
from pathlib import Path
from repro_agent.pytest_results import PytestReport, parse_counts, find_section, parse_pytest_output, summary_line_pattern

FIXTURES = Path(__file__).parent / "fixtures" / "pytest_outputs"

SUMMARY_CASES = [
    ("=================== 1 failed, 24 passed, 2 warnings in 0.32s ===================", {"failed": 1, "passed": 24, "warning": 2}),
    ("==================== 1 failed, 3 passed, 1 warning in 2.05s ====================", {"failed": 1, "passed": 3, "warning": 1}),
    ("============================== 5 failed in 0.64s ===============================", {"failed": 5}),
    ("==== 5 passed in 65.32s (0:01:05) ====", {"passed": 5}),
    ("============================ no tests ran in 0.00s =============================", {}),
    ("=============================== 1 error in 0.08s ===============================", {"error": 1}),
    ("==== 2 failed, 2 passed, 1 skipped, 1 xfailed, 1 xpassed, 1 error in 0.02s =====",
     {"failed": 2, "passed": 2, "skipped": 1, "xfailed": 1, "xpassed": 1, "error": 1}),
]
NOT_SUMMARY_LINES = [
    "=========================== short test summary info ============================",
    "==================================== PASSES ====================================",
    "!!!!!!!!!!!!!!!!!!!! Interrupted: 1 error during collection !!!!!!!!!!!!!!!!!!!!",
]
BAD_BODIES = ["3 banana", "3", "1 failed,2 passed", "", "x passed"]

FIXTURE_SECTIONS = {  # file -> (header index, summary index), 0-based
    "sandbox_1343_envcheck.out": (40, 65),
    "gold_pre_1343.txt": (411, 437),
    "gold_pre_901.txt": (4892, 4898),
    "gold_pre_1139.txt": (391, 433),
    "gold_pre_1733.txt": (716, 721),
}
H = "=========================== short test summary info ============================"
S1 = "============================== 1 passed in 0.01s ==============================="
S2 = "============================== 2 passed in 0.02s ==============================="
EDGE_SECTIONS = [
    ([H, S1, S2], (0, 2)),
    ([S1, H], (None, 0)),
    ([H, "x", H], (2, None)),
    ([S1], (None, 0)),
]

MIX_OUTPUT = """\
=========================== short test summary info ============================
PASSED t/test_mix.py::test_pass
PASSED t/test_mix.py::test_param[c]
SKIPPED [1] t/test_mix.py:4: not today
XFAIL t/test_mix.py::test_xfail - known bug
XPASS t/test_mix.py::test_xpass - fixed now
ERROR t/test_mix.py::test_error - RuntimeError: setup broke
FAILED t/test_mix.py::test_fail - assert 1 == 2
FAILED t/test_mix.py::test_param[a - b] - AssertionError: assert 'a - b' == 'c'
==== 2 failed, 2 passed, 1 skipped, 1 xfailed, 1 xpassed, 1 error in 0.02s =====
"""
MIX_EXPECTED = PytestReport(
    results=(("PASSED", "t/test_mix.py::test_pass"), ("PASSED", "t/test_mix.py::test_param[c]"),
             ("XFAIL", "t/test_mix.py::test_xfail"), ("XPASS", "t/test_mix.py::test_xpass"),
             ("ERROR", "t/test_mix.py::test_error"), ("FAILED", "t/test_mix.py::test_fail"),
             ("FAILED", "t/test_mix.py::test_param[a - b]")),
    skipped=("[1] t/test_mix.py:4: not today",),
    counts={"failed": 2, "passed": 2, "skipped": 1, "xfailed": 1, "xpassed": 1, "error": 1},
)
TEARDOWN_OUTPUT = """\
=========================== short test summary info ============================
PASSED test_td.py::test_x
ERROR test_td.py::test_x - RuntimeError: teardown broke
========================== 1 passed, 1 error in 0.01s ==========================
"""
FIXTURE_REPORTS = {
    "sandbox_1343_envcheck.out": (24, 0, None),
    "gold_pre_1343.txt": (24, 1, "tests/test_marshalling.py::TestUnmarshaller::test_deserialize_wrong_nested_type_with_validates_method"),
    "gold_pre_901.txt": (0, 5, "pydicom/tests/test_config.py::TestDebug::test_debug_off_handler_null"),
    "gold_pre_1139.txt": (38, 3, "pydicom/tests/test_valuerep.py::TestPersonName::test_next"),
    "gold_pre_1733.txt": (3, 1, "test/rules/std_L003_L036_L039_combo_test.py::test__rules__std_L003_L036_L039"),
}
BRACKET_IDS = [
    "pydicom/tests/test_numpy_pixel_data.py::TestNumpy_UnpackBits::test_unpack[ -output7]",
    "pydicom/tests/test_filereader.py::TestUnknownVR::test_fail_decode_msg[[A-0x5b 0x41]",
    "pydicom/tests/test_filereader.py::TestUnknownVR::test_fail_decode_msg[\\x00A-0x00 0x410]",
]
CAPTURED_OUTPUT = """\
==================================== PASSES ====================================
----------------------------- Captured stdout call -----------------------------
PASSED t/fake.py::not_a_result
=========================== short test summary info ============================
PASSED t/test_a.py::test_a
============================== 1 passed in 0.01s ===============================
"""

@pytest.mark.parametrize("body, results", SUMMARY_CASES)
def test_valid_body_matches_the_pattern(body, results):
    assert re.fullmatch(summary_line_pattern, body) is not None
    match = re.fullmatch(summary_line_pattern, body)
    cases = parse_counts(match.group(1))
    assert cases == results

@pytest.mark.parametrize("body", NOT_SUMMARY_LINES)
def test_invalid_body_not_matches_the_pattern(body):
    assert re.fullmatch(summary_line_pattern, body) is None

@pytest.mark.parametrize("body", BAD_BODIES)
def test_bad_bodies_raises(body):
    with pytest.raises(ValueError):
        parse_counts(body)

@pytest.mark.parametrize("file, valid_indices", FIXTURE_SECTIONS.items())
def test_find_section_returns_valid_indices(file, valid_indices):
    filename = FIXTURES / file
    lines = filename.read_text(encoding="utf-8").splitlines()
    indices = find_section(lines)
    assert indices == valid_indices

def test_absence_of_summary_line_returns_none():
    filename = FIXTURES / "sandbox_1343_envcheck.out"
    expected_result = (40, None)
    lines = filename.read_text(encoding="utf-8").splitlines()
    assert find_section(lines[:65]) == expected_result

@pytest.mark.parametrize("lines, valid_indices", EDGE_SECTIONS)
def test_find_section_returns_valid_indices_for_edge_sections(lines, valid_indices):
    indices = find_section(lines)
    assert indices == valid_indices

def test_mix_output_parses_every_status():
    assert parse_pytest_output(MIX_OUTPUT) == MIX_EXPECTED

def test_teardown_pair_keeps_both_entries():
    pytest_report = parse_pytest_output(TEARDOWN_OUTPUT)
    assert pytest_report.counts == {"passed": 1, "error": 1}
    assert pytest_report.results == (("PASSED", "test_td.py::test_x"), ("ERROR", "test_td.py::test_x"))

@pytest.mark.parametrize("filename, expected", FIXTURE_REPORTS.items())
def test_fixture_result_matches(filename, expected):
    path = FIXTURES / filename
    text = path.read_text(encoding="utf-8")
    pytest_report = parse_pytest_output(text)
    pytest_results = pytest_report.results
    passed_entries = sum(1 for status, _ in pytest_results if status == "PASSED")
    failed_entries = sum(1 for status, _ in pytest_results if status == "FAILED")
    assert expected[0] == pytest_report.counts.get("passed",0) == passed_entries
    assert expected[1] == pytest_report.counts.get("failed", 0) == failed_entries
    if expected[2] is not None:
        assert ("FAILED", expected[2]) in pytest_results

def test_absence_of_summary_line_returns_counts_none():
    filename = FIXTURES / "sandbox_1343_envcheck.out"
    lines = filename.read_text(encoding="utf-8").splitlines()
    text = "\n".join(lines[:65])
    pytest_report = parse_pytest_output(text)
    assert pytest_report.counts is None
    assert len(pytest_report.results) == 24

def test_presence_of_only_summary_line_returns_empty_report():
    text = "============================ no tests ran in 0.00s ============================="
    assert parse_pytest_output(text) == PytestReport(results=(), skipped=(), counts={})

def test_no_text_returns_empty_report_with_none_counts():
    text = ""
    assert parse_pytest_output(text) == PytestReport(results=(), skipped=(), counts=None)

def test_901_env_check_fixture():
    filename = "sandbox_901_envcheck.out"
    filepath = FIXTURES / filename
    text = filepath.read_text(encoding="utf-8")
    pytest_report = parse_pytest_output(text)
    pytest_results = pytest_report.results
    passed_entries = sum(1 for status, _ in pytest_results if status == "PASSED")
    failed_entries = sum(1 for status, _ in pytest_results if status == "FAILED")
    error_entries = sum(1 for status, _ in pytest_results if status == "ERROR")
    assert pytest_report.counts == {"failed": 1, "passed": 1168, "skipped": 165, "warning": 1, "error": 6}
    assert len(pytest_report.skipped) == 120
    assert passed_entries == 1168
    assert failed_entries == 1
    assert error_entries == 6
    assert ("FAILED", "pydicom/tests/test_filereader.py::TestReader::test_UTF8_filename") in pytest_results
    for node_id in BRACKET_IDS:
        assert ("PASSED", node_id) in pytest_results


def test_results_ignore_lines_outside_short_summary():
    pytest_report = parse_pytest_output(CAPTURED_OUTPUT)
    assert pytest_report.results == (("PASSED", "t/test_a.py::test_a"),)
    