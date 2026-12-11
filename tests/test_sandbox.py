import pytest
import math
import dataclasses
import re
import io
from repro_agent.sandbox import Limits, RunResult, new_container_name, build_run_argv, read_capped, _truncation_marker, run, _parse_inspect_output, _first_line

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
    truncated=False,
    errors=()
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

capped_reader_cases = [
    # (data, cap, expected_output, expected_total, expected_truncated)
    (b"", 10, b"", 0, False),                                    # empty stream
    (b"ABCDE", 10, b"ABCDE", 5, False),                          # under cap
    (b"ABCDEFGHIJ", 10, b"ABCDEFGHIJ", 10, False),               # exactly at cap
    (b"ABCDEFGHIJK", 10,
     b"ABCDE\n[... 1 bytes truncated ...]\nGHIJK", 11, True),    # one byte over
    (b"ABCDEFGHIJKLMNOPQRST", 10,
     b"ABCDE\n[... 10 bytes truncated ...]\nPQRST", 20, True),   # well over
    (b"ABCDEFGHIJ", 7,
     b"ABC\n[... 3 bytes truncated ...]\nGHIJ", 10, True),       # odd cap: head 3, tail 4
    (b"ABC", 1,
     b"\n[... 2 bytes truncated ...]\nC", 3, True),              # cap 1: head 0, tail 1
    (bytes(range(256)), 1000, bytes(range(256)), 256, False),    # every byte value survives
    (b"\xff\xfe" * 10, 10,
     b"\xff\xfe\xff\xfe\xff\n[... 10 bytes truncated ...]\n\xfe\xff\xfe\xff\xfe", 20, True),  # invalid UTF-8, cut
]

chunk_sizes_for_capped_reader = [1, 3, 4096]

bad_chunk_sizes = [0, -1]

valid_inspect = [(b"false 0\n", (False, 0)), (b"true 137\n", (True, 137)), (b"false 1", (False, 1))]

invalid_inspect = [b"", b"\n", b"true\n", b"maybe 137\n", b"True 137\n", b"true 137 extra\n", b"false abc\n"]

first_line_cases = [(b"", "(no stderr)"), (b"Error: x\nmore\n", "Error: x"), (b"\xff bad\n", "\ufffd bad")]

fake_docker_daemon_down = """#!/bin/sh
case "$1" in
  run) echo "failed to connect to the docker API at unix:///var/run/docker.sock" >&2; exit 1;;
  *) echo "Error: daemon unreachable" >&2; exit 1;;
esac
"""

fake_docker_oom = """#!/bin/sh
case "$1" in
  run) echo "Killed"; exit 137;;
  inspect) echo "true 137"; exit 0;;
  rm) exit 0;;
  *) exit 1;;
esac
"""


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

@pytest.mark.parametrize("data, cap, expected_output, expected_total, expected_truncated", capped_reader_cases)
@pytest.mark.parametrize("size", chunk_sizes_for_capped_reader)
def test_capped_read_params_match(data, cap, expected_output, expected_total, expected_truncated, size):
    output, total_output_size, is_truncated = read_capped(io.BytesIO(data), cap, size)
    assert expected_output == output, "Actual output didn't match the expected output"
    assert expected_total == total_output_size, "Actual output size didn't match the expected output size"
    assert expected_truncated == is_truncated, f"Actual: {is_truncated!r}, Expected: {expected_truncated!r}"

def test_bytes_read_and_output_byte_count():
    stream = io.BytesIO(b"a" * 1_000_000)
    cap = 100
    size = 64000
    output, total_output_size, is_truncated = read_capped(stream, cap, size)

    assert stream.read() == b"", "Reader didn't consume the stream until EOF"
    assert total_output_size == 1_000_000, "Total output size doesn't match the stream length"
    assert is_truncated, "The output isn't truncated despite the cap being smaller than length of the stream"

def test_truncation_marker_writes_marker_in_literal():
    assert _truncation_marker(10) == b"\n[... 10 bytes truncated ...]\n", "The marker doesn't follow the format"

@pytest.mark.parametrize("size", bad_chunk_sizes)
def test_bad_chunk_size_for_capped_read(size):
    with pytest.raises(ValueError, match="chunk_size"):
        read_capped(io.BytesIO(b"aa"), 1, size)

def test_capped_read_output_type_is_bytes():
    cap = 100
    size = 64

    stream_1 = io.BytesIO(b"abc")
    output_1, total_output_size, is_truncated = read_capped(stream_1, cap, size)
    assert type(output_1) is bytes, "Capped reader returned output which is not of type bytes"

    stream_2 = io.BytesIO(b"abc"*100)
    output_2, total_output_size, is_truncated = read_capped(stream_2, cap, size)
    assert type(output_2) is bytes, "Capped reader returned output which is not of type bytes"

def test_run_without_docker_binary_returns_no_exit_code(monkeypatch):
    monkeypatch.setenv("PATH", "")
    result = run("img", ["true"], Limits(**VALID))
    assert result.exit_code is None, f"Expected exit_code None when docker is missing, got {result.exit_code!r}"
    assert result.output == b"", f"Expected empty output, got {result.output!r}"
    assert not result.timed_out, "A missing docker binary was reported as a timeout"
    assert result.oom_killed is None, ""
    assert result.errors == ("docker binary not found",), ""

@pytest.mark.parametrize("data, expected_result", valid_inspect)
def test_parser_accepts_valid_cases(data, expected_result):
    oom_killed, exit_code = _parse_inspect_output(data)
    assert oom_killed == expected_result[0], f"Actual result {oom_killed!r} didn't match the expected result {expected_result[0]!r}"
    assert exit_code  == expected_result[1], f"Actual result {exit_code!r} didn't match the expected result {expected_result[1]!r}"
    assert type(oom_killed) == type(expected_result[0]), f"Actual result {oom_killed!r} is not a boolean value"
    assert type(exit_code) == type(expected_result[1]), f"Actual result {exit_code!r} is not an integer"

@pytest.mark.parametrize("data", invalid_inspect)
def test_parser_rejects_invalid_cases(data):
    with pytest.raises(ValueError):
        oom_killed, exit_code = _parse_inspect_output(data)

@pytest.mark.parametrize("data, expected_output", first_line_cases)
def test_first_line_splits_matches_exactly(data, expected_output):
    first_line = _first_line(data)
    assert first_line == expected_output, f"The first line {first_line!r} didn't match the expected output {expected_output!r}"

def test_daemon_unreachable(tmp_path, monkeypatch):
    # A dead daemon must never look like a test result: no container ran, so nothing was inspected.
    tool = tmp_path / "docker"
    tool.write_text(fake_docker_daemon_down)
    tool.chmod(0o755)
    monkeypatch.setenv("PATH", str(tmp_path))
    result = run("img", ["true"], Limits(**VALID))
    
    assert result.exit_code is None, f"daemon down must give exit_code None, got {result.exit_code!r}"
    assert result.oom_killed is None, f"inspect never succeeded, so oom_killed must be None, got {result.oom_killed!r}"
    assert result.timed_out is False, "a fast client failure was reported as a timeout"
    assert b"failed to connect to the docker API" in result.output, f"Docker's own error text missing from output: {result.output!r}"
    assert any(error.startswith("inspect:") for error in result.errors), f"no 'inspect:' entry in errors: {result.errors!r}"

def test_succesful_inspects(tmp_path, monkeypatch):
    # The values parsed from `docker inspect` must reach RunResult.
    tool = tmp_path / "docker"
    tool.write_text(fake_docker_oom)
    tool.chmod(0o755)
    monkeypatch.setenv("PATH", str(tmp_path))
    result = run("img", ["true"], Limits(**VALID))

    assert result.exit_code == 137, f"expected the container's exit 137, got {result.exit_code!r}"
    assert result.oom_killed is True, f"inspect printed true, result has {result.oom_killed!r}"
    assert result.errors == (), f"a clean inspect and rm recorded errors: {result.errors!r}"
