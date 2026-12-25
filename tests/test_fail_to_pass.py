from pathlib import Path
import pytest
from repro_agent.fail_to_pass import (
    BUCKETS, FAIL_TO_PASS, PASS_TO_PASS, FAIL_TO_FAIL, PASS_TO_FAIL, UNMATCHED,
    status_map, transitions,
)
from repro_agent.pytest_results import parse_pytest_output

FIXTURES = Path(__file__).parent / "fixtures" / "pytest_outputs"

T = "tests/test_a.py::test_one"

SINGLE_STATUS = [
    ("PASSED", "P"),
    ("FAILED", "F"),
    ("ERROR", "X"),
    ("XFAIL", "X"),
    ("XPASS", "X"),
]

REPEATED_STATUS = [
    ((("PASSED", T), ("ERROR", T)), "X"),
    ((("ERROR", T), ("PASSED", T)), "X"),
    ((("FAILED", T), ("ERROR", T)), "F"),
    ((("ERROR", T), ("FAILED", T)), "F"),
]

REAL_FILE = "gold_pre_1343.txt"
REAL_FAILED = "tests/test_marshalling.py::TestUnmarshaller::test_deserialize_wrong_nested_type_with_validates_method"
REAL_PASSED = "tests/test_marshalling.py::TestUnmarshaller::test_stores_errors"

PAIRS = [
    ("P", "P", PASS_TO_PASS), ("P", "F", PASS_TO_FAIL), ("P", "X", PASS_TO_FAIL),
    ("F", "P", FAIL_TO_PASS), ("F", "F", FAIL_TO_FAIL), ("F", "X", UNMATCHED),
    ("X", "P", FAIL_TO_PASS), ("X", "F", FAIL_TO_FAIL), ("X", "X", UNMATCHED),
]

ONLY_POST = ({}, {T: "P"})
ONLY_PRE = ({T: "F"}, {})

SORT_PRE = {"t.py::d": "F", "t.py::a": "F", "t.py::e": "F", "t.py::c": "F", "t.py::b": "F"}
SORT_POST = {"t.py::d": "P", "t.py::a": "P", "t.py::e": "P", "t.py::c": "P", "t.py::b": "P"}


@pytest.mark.parametrize("status, letter", SINGLE_STATUS)
def test_single_status_maps_to_letter(status, letter):
    nodeid_status_map = status_map(((status, T),))
    assert nodeid_status_map[T] == letter

@pytest.mark.parametrize("repeated_status, final_status", REPEATED_STATUS)
def test_repeated_status_maps_to_one_letter(repeated_status, final_status):
    nodeid_status_map = status_map(repeated_status)
    assert nodeid_status_map[T] == final_status

def test_no_results_give_empty_status_map():
    nodeid_status_map = status_map(())
    assert nodeid_status_map == {}

def test_status_map_works_on_real_output():
    text = (FIXTURES / REAL_FILE).read_text(encoding="utf-8")
    pytest_report = parse_pytest_output(text)
    nodeid_status_map = status_map(pytest_report.results)
    assert nodeid_status_map[REAL_PASSED] == "P"
    assert nodeid_status_map[REAL_FAILED] == "F"

@pytest.mark.parametrize("pre, post, expected_bucket", PAIRS)
def test_pair_lands_only_in_its_bucket(pre, post, expected_bucket):
    nodeid_transitions = transitions({T: pre}, {T: post})
    expected_result = {bucket: () for bucket in BUCKETS}
    expected_result[expected_bucket] = (T,)
    assert nodeid_transitions == expected_result

def test_missing_after_fix_is_unmatched():
    nodeid_transitions = transitions(ONLY_PRE[0], ONLY_PRE[1])
    assert nodeid_transitions[UNMATCHED] == (T,)

def test_new_passing_test_is_fail_to_pass():
    nodeid_transitions = transitions(ONLY_POST[0], ONLY_POST[1])
    assert nodeid_transitions[FAIL_TO_PASS] == (T,)

def test_empty_maps_give_all_buckets():
    nodeid_transitions = transitions({}, {})
    expected_result = {bucket: () for bucket in BUCKETS}
    assert nodeid_transitions == expected_result

def test_bucket_is_a_sorted_tuple():
    nodeid_transitions = transitions(SORT_PRE, SORT_POST)
    tests = sorted(SORT_PRE)
    assert nodeid_transitions[FAIL_TO_PASS] == tuple(tests)
