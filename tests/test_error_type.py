import pytest
from pathlib import Path
from repro_agent.pytest_results import FailureRecord, error_type, read_failures

JUNIT = Path(__file__).parent / "fixtures" / "junit"

SYNTAX = """E     File "/testbed/t/test_a.py", line 1
E       def f(:
E             ^
E   SyntaxError: invalid syntax"""

SEVERAL_LINES = """pkg/deps.py:1: in <module>
    raise ImportError(message)
E   ImportError: Unable to import required dependencies:
E   numpy: No module named numpy"""

CHAINED = """pkg/ch.py:2: in <module>
    import not_there
E   ModuleNotFoundError: No module named 'not_there'

The above exception was the direct cause of the following exception:
t/test_a.py:1: in <module>
    import pkg.ch
E   RuntimeError: needs not_there"""

NO_E_LINES = """Hint: check the file name
something else"""

CAPITAL_E_ONLY = "Error: something pytest wrote"

CAPITAL_E_ABOVE = """Error: collecting
E   ValueError: x"""

COLLECTION_TRACEBACKS = [
    pytest.param(SYNTAX, "SyntaxError", id="skips-indented-lines"),
    pytest.param(SEVERAL_LINES, "ImportError", id="several-lines-gives-the-first"),
    pytest.param(CHAINED, "RuntimeError", id="chained-gives-the-final-one"),
    pytest.param(NO_E_LINES, None, id="no-E-lines"),
    pytest.param(CAPITAL_E_ONLY, None, id="capital-E-is-not-an-E-line"),
    pytest.param(CAPITAL_E_ABOVE, "ValueError", id="capital-E-above-the-group"),
]

KINDS_EXPECTED = [
    ("test_bare_assert", "AssertionError"),
    ("test_repo_exception", "TypeError"),
    ("test_import_inside", "ModuleNotFoundError"),
    ("test_chained", "ValueError"),
    ("test_setup", "TypeError"),
    ("test_teardown", "TypeError"),
]

COLLECTION_EXPECTED = [
    ("t.test_outside_import", "ModuleNotFoundError"),
    ("t.test_inside_import", "ImportError"),
]

MESSAGES = [
    pytest.param("call", "KeyError: 'a: b'", "KeyError", id="stops-at-the-first-colon"),
    pytest.param("call", "StopIteration", "StopIteration", id="no-colon"),
    pytest.param("call", "Failed: DID NOT RAISE <class 'ValueError'>", "Failed", id="name-without-Error"),
    pytest.param("call", "test_m.Custom: x", "test_m.Custom", id="dotted-name"),
    pytest.param("call", "assert {'a': 1} == {'a': 2}", "AssertionError", id="bare-assert"),
    pytest.param("call", "ValueError: cannot assert this", "ValueError", id="assert-inside-the-message"),
    pytest.param("call", "assertions.BadShape: x", "assertions.BadShape", id="module-name-starts-with-assert"),
    pytest.param("call", "ValueError: first\nTypeError: second", "ValueError", id="second-line-ignored"),
    pytest.param("call", "AssertionError: numbers differ assert 1 == 2", "AssertionError", id="lines-joined-by-a-space"),
    pytest.param("call", "an Error happened: x", None, id="text-with-spaces"),
    pytest.param("call", "config.ini is missing: x", None, id="only-one-piece-is-a-name"),
    pytest.param("call", "", None, id="empty-message"),
    pytest.param("setup", 'failed on setup with "ValueError"', "ValueError", id="setup-wrapper-removed"),
    pytest.param("teardown", 'failed on teardown with "KeyError"', "KeyError", id="teardown-wrapper-removed"),
]


def test_kinds_report_gives_the_right_types():
    xml_text = (JUNIT / "kinds.xml").read_text(encoding="utf-8")
    failure_records = read_failures(xml_text)
    error_types = [(record.name, error_type(record)) for record in failure_records]
    assert error_types == KINDS_EXPECTED

def test_collection_report_gives_the_right_types():
    xml_text = (JUNIT / "collection.xml").read_text(encoding="utf-8")
    failure_records = read_failures(xml_text)
    error_types = [(record.name, error_type(record)) for record in failure_records]
    assert error_types == COLLECTION_EXPECTED
    
@pytest.mark.parametrize("traceback, expected", COLLECTION_TRACEBACKS)
def test_failure_record_gets_correct_error_type_based_on_traceback(traceback, expected):
    failure_record = FailureRecord(classname="x", name="y", phase="collection", message="collection failure", traceback=traceback)
    assert error_type(failure_record) == expected

@pytest.mark.parametrize("phase, message, expected", MESSAGES)
def test_failure_record_gets_correct_error_type_based_on_message(phase, message, expected):
    failure_record = FailureRecord(classname="x", name="y", phase=phase, message=message, traceback="")
    assert error_type(failure_record) == expected