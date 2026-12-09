import pytest
import math
import dataclasses
import re
from repro_agent.sandbox import Limits, RunResult, new_container_name, build_run_argv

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

CMD = dict(
    image="marshmallow-1",
    argv=["command1", "command2", "command3"],
    limits=Limits(**VALID),
    name="hello-world",
    use_stdin=True
)

bad_values_for_sandbox = [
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

accepted_cases_for_sandbox = [
    ("cpus", 0.5), ("cpus", 2), ("timeout_s", 30), ("timeout_s", 0.1),
]

absent_flags_for_argument_builder = ["--rm", "-t", "--tty", "-e", "--env", "-v", "--volume", "--mount", "--privileged", "-p", "--publish"]

flag_values_for_argument_builder = [
    ("--name", "hello-world"),
    ("--label", "repro-agent=1"),
    ("--network", "none"),
    ("--memory", str(256 * 1024 * 1024)),
    ("--memory-swap", str(256 * 1024 * 1024)),
    ("--pids-limit", "64"),
    ("--cpus", "1.0"),
    ("--user", "1000:1000"),
    ("--cap-drop", "ALL"),
    ("--security-opt", "no-new-privileges"),
]

bad_inputs_for_argument_builder = [
    ("image", "", ValueError),
    ("image", "--privileged", ValueError),
    ("image", "-i", ValueError),
    ("image", None, TypeError),
    ("image", 123, TypeError),
    ("argv", [], ValueError),
    ("argv", "pytest", TypeError),
    ("argv", "", TypeError),
    ("argv", None, TypeError),
    ("argv", ("pytest",), TypeError),
    ("argv", ["pytest", 3], TypeError),
    ("argv", ["pytest", None], TypeError),
    ("argv", ["pytest", b"-q"], TypeError),
]

hostile_inner_argvs = [
    ["--privileged"],
    ["--user", "0:0"],
    ["--network", "host"],
    ["-v", "/:/host"],
]

def test_sandbox_limits_built_with_input_values():
    limits = Limits(**VALID)

    for field, expected_value in VALID.items():
        actual_value = getattr(limits, field)
        assert actual_value == expected_value, f"Field {field} was {actual_value}. Expected {expected_value}"


@pytest.mark.parametrize("field, value, expected_error", bad_values_for_sandbox)
def test_bad_values_for_sandbox_limits(field, value, expected_error):
    kwargs = {**VALID, field: value}
    with pytest.raises(expected_error, match=field):
        Limits(**kwargs)

@pytest.mark.parametrize("field, value", accepted_cases_for_sandbox)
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

def test_different_new_container_name_calls_gives_different_names():
    container_1 = new_container_name()
    container_2 = new_container_name()
    assert container_1 != container_2, "The two container names are constant"

def test_arg_builder_list_starts_with_docker_run_command():
    cmd = build_run_argv(**CMD)
    assert cmd[0] == "docker" and cmd[1] == "run", "The arg builder first command is not docker run"

@pytest.mark.parametrize("flag", absent_flags_for_argument_builder)
def test_absent_flags_in_built_arguments(flag):
    cmd = build_run_argv(**CMD)
    assert flag not in cmd, f"Flag {flag} found in arguments"

def test_image_comes_before_inner_argv_in_arg_builder_list():
    inner_argv_length = len(CMD['argv'])
    cmd = build_run_argv(**CMD)
    assert cmd[-(inner_argv_length+1)] == CMD['image'], "The image is not present immediately behind to inner argv list."
    assert cmd[-inner_argv_length:] == CMD['argv'], "The inner argv is not the tail in the list"

@pytest.mark.parametrize("hostile_argv", hostile_inner_argvs)
def test_hostile_inner_argv_shows_up_only_in_tail(hostile_argv):
    cmd_1 = build_run_argv(**CMD)
    kwargs = {**CMD, "argv": hostile_argv}
    cmd_2 = build_run_argv(**kwargs)

    cmd_1_argv_length = len(CMD["argv"])
    cmd_2_argv_length = len(hostile_argv)

    assert cmd_1[:-cmd_1_argv_length] == cmd_2[:-cmd_2_argv_length], "The hostile inner argv's changed the previous builder arguments"
    assert cmd_2[-cmd_2_argv_length:] == hostile_argv

def test_use_stdin_flag_determines_presence_of_i_in_list():
    cmd = build_run_argv(**CMD)
    assert "-i" in cmd, "-i flag not present in arg list despite use_stdin being true"

    image_index = cmd.index(CMD["image"])
    assert cmd[image_index-1] == "-i", "-i flag is not present immediately behind the image"

    kwargs = {**CMD, "use_stdin": False}
    cmd = build_run_argv(**kwargs)
    assert "-i" not in cmd, "-i flag present despite use_stdin being false"

def test_every_element_in_argument_list_is_string():
    cmd = build_run_argv(**CMD)
    assert all(isinstance(arg, str) for arg in cmd), "Argument list contains not string values"

@pytest.mark.parametrize("flag, value", flag_values_for_argument_builder)
def test_flag_values_for_argument_builder_matches_exactly(flag, value):
    cmd = build_run_argv(**CMD)
    assert flag in cmd, f"The flag {flag!r} is not present in the argument list"

    flag_index = cmd.index(flag)
    assert cmd[flag_index+1] == value, f"The flag's {flag!r} actual value {cmd[flag_index+1]!r} didn't match the expected value {value!r}"

@pytest.mark.parametrize("field, value, expected_error", bad_inputs_for_argument_builder)
def test_bad_inputs_for_argument_builder(field, value, expected_error):
    kwargs = {**CMD, field: value}
    with pytest.raises(expected_error, match=field):
        cmd = build_run_argv(**kwargs)
