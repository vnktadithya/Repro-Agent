import pytest
import re
from pathlib import Path
from repro_agent.pytest_results import parse_counts, find_section, summary_line_pattern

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
    