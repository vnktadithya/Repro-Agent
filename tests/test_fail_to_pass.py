import pytest
from pathlib import Path
from dataclasses import FrozenInstanceError
from repro_agent.fail_to_pass import (
    BUCKETS, FAIL_TO_PASS, PASS_TO_PASS, FAIL_TO_FAIL, PASS_TO_FAIL, UNMATCHED,
    status_map, transitions, swt_verdict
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

OLD, FLAG, NEW, EXTRA = "t.py::test_old", "t.py::test_flag", "t.py::test_new", "t.py::test_extra"

# the repo's own tests, no agent involved
BASE = ({OLD: "P", FLAG: "F"}, {OLD: "P", FLAG: "P"})

# runs that include the agent's changes, compared with BASE
NEW_FAILS_THEN_PASSES = ({OLD: "P", FLAG: "F", NEW: "F"}, {OLD: "P", FLAG: "P", NEW: "P"})
NEW_ALWAYS_PASSES = ({OLD: "P", FLAG: "F", NEW: "P"}, {OLD: "P", FLAG: "P", NEW: "P"})
FLAG_DELETED = ({OLD: "P", NEW: "F"}, {OLD: "P", NEW: "P"})
OLD_BREAKS = ({OLD: "P", FLAG: "F", NEW: "F"}, {OLD: "F", FLAG: "P", NEW: "P"})
EXTRA_ALWAYS_FAILS = ({OLD: "P", FLAG: "F", NEW: "F", EXTRA: "F"}, {OLD: "P", FLAG: "P", NEW: "P", EXTRA: "F"})
EXTRA_ALWAYS_ERRORS = ({OLD: "P", FLAG: "F", NEW: "F", EXTRA: "X"}, {OLD: "P", FLAG: "P", NEW: "P", EXTRA: "X"})

# a repo that already has one P->F and one F->F test of its own
MESSY_BASE = ({"t.py::breaks": "P", "t.py::stuck": "F"}, {"t.py::breaks": "F", "t.py::stuck": "F"})
MESSY_PLUS_NEW = ({"t.py::breaks": "P", "t.py::stuck": "F", NEW: "F"}, {"t.py::breaks": "F", "t.py::stuck": "F", NEW: "P"})

VERDICT_CASES = [
    pytest.param(NEW_FAILS_THEN_PASSES, BASE, True, id="new-test-f2p"),
    pytest.param(NEW_ALWAYS_PASSES, BASE, False, id="new-test-p2p"),
    pytest.param(FLAG_DELETED, BASE, False, id="old-flag-deleted"),
    pytest.param(OLD_BREAKS, BASE, False, id="old-test-p2f"),
    pytest.param(EXTRA_ALWAYS_FAILS, BASE, False, id="extra-test-f2f"),
    pytest.param(EXTRA_ALWAYS_ERRORS, BASE, True, id="extra-test-x2x"),
    pytest.param(MESSY_PLUS_NEW, MESSY_BASE, True, id="messy-test"),
]

# all four tuples filled at once, out of order on purpose
LOST = [f"t.py::lost_{c}" for c in "dbeac"]
ADDED = [f"t.py::added_{c}" for c in "dbeac"]
BROKEN = [f"t.py::broken_{c}" for c in "dbeac"]
STUCK = [f"t.py::stuck_{c}" for c in "dbeac"]

BIG_BASE = (
    {**dict.fromkeys(LOST, "F"), **dict.fromkeys(BROKEN, "P")},
    {**dict.fromkeys(LOST, "P"), **dict.fromkeys(BROKEN, "P")},
)
BIG_AGENT = (
    {**dict.fromkeys(ADDED, "F"), **dict.fromkeys(BROKEN, "P"), **dict.fromkeys(STUCK, "F")},
    {**dict.fromkeys(ADDED, "P"), **dict.fromkeys(BROKEN, "F"), **dict.fromkeys(STUCK, "F")},
)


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

@pytest.mark.parametrize("pred, base, expected", VERDICT_CASES)
def test_verdict_cases_resolved_correctly(pred, base, expected):
    base_nodeid_transitions = transitions(base[0], base[1])
    pred_nodeid_transitions = transitions(pred[0], pred[1])
    verdict = swt_verdict(pred=pred_nodeid_transitions, base=base_nodeid_transitions)
    assert verdict.resolved is expected

def test_verdict_fields_matches_expected_output():
    base_nodeid_transitions = transitions(BIG_BASE[0], BIG_BASE[1])
    pred_nodeid_transitions = transitions(BIG_AGENT[0], BIG_AGENT[1])
    verdict = swt_verdict(pred=pred_nodeid_transitions, base=base_nodeid_transitions)
    assert verdict.added_f2f == tuple(sorted(STUCK))
    assert verdict.added_f2p == tuple(sorted(ADDED))
    assert verdict.added_p2f == tuple(sorted(BROKEN))
    assert verdict.missing_f2p == tuple(sorted(LOST))

def test_swt_verdict_cannot_be_modified():
    base_nodeid_transitions = transitions(BIG_BASE[0], BIG_BASE[1])
    pred_nodeid_transitions = transitions(BIG_AGENT[0], BIG_AGENT[1])
    verdict = swt_verdict(pred=pred_nodeid_transitions, base=base_nodeid_transitions)
    with pytest.raises(FrozenInstanceError):
        verdict.resolved = False
