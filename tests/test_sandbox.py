import pytest
import math
import dataclasses
import re
from repro_agent.sandbox import Limits, RunResult, new_container_name

VALID = dict(
    memory_bytes=256 * 1024 * 1024,
    pids=64,
    cpus=1.0,
    timeout_s=30.0,
    output_cap_bytes=64 * 1024,
)

RUNRESULT_FIELDS = dict(
    image="image-1",
    limits=Limits(**VALID),
    container_name="container-1",
    exit_code=1,
    timed_out=False,
    oom_killed=True,
    duration_s=10.5,
    output=b"hello",
    output_bytes_total=128,
    truncated=False
)

test_cases = [
    # positivity
    ("memory_bytes", 0, ValueError), ("memory_bytes", -1, ValueError),
    ("pids", 0, ValueError), ("pids", -1, ValueError),
    ("cpus", 0, ValueError), ("cpus", -0.5, ValueError),
    ("timeout_s", 0, ValueError), ("timeout_s", -1.0, ValueError),
    ("output_cap_bytes", 0, ValueError), ("output_cap_bytes", -1, ValueError),
    # finiteness (inf would silently disable the deadline)
    ("cpus", math.inf, ValueError), ("cpus", math.nan, ValueError),
    ("timeout_s", math.inf, ValueError), ("timeout_s", -math.inf, ValueError),
    ("timeout_s", math.nan, ValueError),
    # bool is a subclass of int; False also pins the check order (type before positivity)
    ("memory_bytes", True, TypeError), ("pids", True, TypeError), ("pids", False, TypeError),
    ("output_cap_bytes", True, TypeError), ("cpus", True, TypeError), ("timeout_s", True, TypeError),
    # wrong types
    ("memory_bytes", 1.5, TypeError), ("pids", 64.0, TypeError),
    ("output_cap_bytes", "65536", TypeError), ("cpus", "1", TypeError), ("timeout_s", None, TypeError),
]

accepted_cases = [
    ("cpus", 0.5), ("cpus", 2), ("timeout_s", 30), ("timeout_s", 0.1),
]

def test_sandbox_limits_built_with_input_values():
    limits = Limits(**VALID)

    for field, expected_value in VALID.items():
        actual_value = getattr(limits, field)
        assert actual_value == expected_value, f"Field {field} was {actual_value}. Expected {expected_value}"


@pytest.mark.parametrize("field, value, expected_error", test_cases)
def test_bad_values_for_sandbox_limits(field, value, expected_error):
    kwargs = {**VALID, field: value}
    with pytest.raises(expected_error, match=field):
        Limits(**kwargs)

@pytest.mark.parametrize("field, value", accepted_cases)
def test_acceptable_values_for_sandbox_limits_fields(field, value):
    kwargs = {**VALID, field: value}
    limits = Limits(**kwargs)
    assert getattr(limits, field) == value, f"Value {value} for field {field} is not stored differently as {getattr(limits, field)}"

def test_limits_class_is_frozen_after_building_once():
    limits = Limits(**VALID)
    with pytest.raises(dataclasses.FrozenInstanceError):
        limits.pids = 32    # type: ignore

def test_run_result_class_is_frozen_after_building_once():
    run_result = RunResult(**RUNRESULT_FIELDS)
    with pytest.raises(dataclasses.FrozenInstanceError):
        run_result.oom_killed = False   # type: ignore

def test_container_name_matches_naming_convention():
    container = new_container_name()
    assert re.fullmatch(r"repro-[0-9a-f]{12}", container), "The container didn't match the naming convention"

def test_different_run_result_calls_gives_different_names():
    container_1 = new_container_name()
    container_2 = new_container_name()
    assert container_1 != container_2, "The two container names are constants"
