from pathlib import Path
import pytest
from repro_agent.pytest_results import FailureRecord, read_failures

JUNIT = Path(__file__).parent / "fixtures" / "junit"

NO_FAILURES = '<testsuites><testcase classname="t.test_a" name="test_ok" /></testsuites>'

ONE_FAILURE = (
    '<testsuites><testcase classname="t.test_b.TestC" name="test_x">'
    '<failure message="KeyError: \'k\'">E   KeyError: \'k\'</failure></testcase></testsuites>'
)
NO_TRACEBACK = (
    '<testsuites><testcase classname="t.test_a" name="test_e">'
    '<failure message="boom" /></testcase></testsuites>'
)
# the same test name in two files
SAME_NAME = (
    '<testsuites>'
    '<testcase classname="t.test_a.TestC" name="test_x"><failure message="first">a</failure></testcase>'
    '<testcase classname="t.test_b.TestC" name="test_x"><failure message="second">b</failure></testcase>'
    '</testsuites>'
)

BAD_REPORTS = [
    pytest.param("<!DOCTYPE testsuites>" + NO_FAILURES, id="doctype"),
    pytest.param(NO_FAILURES[:-5], id="cut-off"),
    pytest.param("", id="empty"),
    pytest.param('<a><testcase classname="c" name="n"><error message="something new">x</error></testcase></a>', id="unknown-error"),
    pytest.param('<a><testcase classname="c" name="n"><error>x</error></testcase></a>', id="error-without-message"),
]

# (test name, phase), in file order
KINDS_EXPECTED = [
    ("test_bare_assert", "call"),
    ("test_repo_exception", "call"),
    ("test_import_inside", "call"),
    ("test_chained", "call"),
    ("test_setup", "setup"),
    ("test_teardown", "teardown"),
]

# (name in the report, the import that failed), in file order
COLLECTION_EXPECTED = [
    ("t.test_outside_import", "not_there"),
    ("t.test_inside_import", "new_name"),
]

def test_only_failing_tests_come_back_in_order():
    xml_text = (JUNIT / "kinds.xml").read_text(encoding="utf-8")
    failure_records = read_failures(xml_text)
    kinds_actual = [(record.name, record.phase) for record in failure_records]
    assert kinds_actual == KINDS_EXPECTED

def test_files_come_back_as_collection_failures():
    xml_text = (JUNIT / "collection.xml").read_text(encoding="utf-8")
    failure_records = read_failures(xml_text)
    record_1, record_2 = failure_records
    assert len(failure_records) == len(COLLECTION_EXPECTED)
    assert record_1.name == "t.test_outside_import"
    assert record_2.name == "t.test_inside_import"
    assert record_1.phase == "collection"
    assert record_2.phase == "collection"
    assert "not_there" in record_1.traceback
    assert "new_name" in record_2.traceback

def test_one_failure_record_returns_correct_fields():
    failure_records = read_failures(ONE_FAILURE)
    record = failure_records[0]
    assert record.name == "test_x"
    assert record.classname == "t.test_b.TestC"
    assert record.message == "KeyError: \'k\'"
    assert record.phase == "call"
    assert record.traceback == "E   KeyError: \'k\'"

def test_no_failure_record_returns_empty():
    failure_records = read_failures(NO_FAILURES)
    assert failure_records == ()

def test_absence_of_traceback_returns_empty_string():
    failure_records = read_failures(NO_TRACEBACK)
    record = failure_records[0]
    assert record.traceback == ""

def test_same_test_names_from_different_files_are_differentiated():
    failure_records = read_failures(SAME_NAME)
    record_1, record_2 = failure_records
    assert record_1.classname == "t.test_a.TestC"
    assert record_2.classname == "t.test_b.TestC"

@pytest.mark.parametrize("xml_text", BAD_REPORTS)
def test_bad_text_raises_value_error(xml_text):
    with pytest.raises(ValueError):
        read_failures(xml_text)