"""Run one command in a fresh isolated container, inspect the result and remove the container at the end.

The security controls (non-root user, caps dropped, network off, no-new-privileges) are fixed by the sandbox.
The sandbox knows nothing about the repo or the code it is going to run.
The caller hands over the image, commands, stdin and limits to the sandbox.
"""

import math
import uuid
import time
import subprocess
import threading
from typing import BinaryIO
from dataclasses import dataclass

CONTAINER_USER = "1000:1000"
LABEL = "repro-agent=1"
NAME_PREFIX = "repro-"
DOCKER_CMD_TIMEOUT_S = 30 # time out for Docker's own commands and not a container limit

def new_container_name()-> str:
    return NAME_PREFIX + uuid.uuid4().hex[:12]


@dataclass(frozen=True)
class Limits:
    memory_bytes: int
    pids: int
    cpus: float
    timeout_s: float
    output_cap_bytes: int

    def __post_init__(self):

        int_fields = ("memory_bytes", "pids", "output_cap_bytes")
        float_fields = ("cpus", "timeout_s")

        for name in int_fields:
            value = getattr(self, name)
            if isinstance(value, bool):
                raise TypeError(f"{name} expected to be an int, got {value!r}")
            if not isinstance(value, int):
                raise TypeError(f"{name} must be an int value, got {value!r}")
            if value <= 0:
                raise ValueError(f"{name} must be > 0, got {value!r}")

        for name in float_fields:
            value = getattr(self, name)
            if isinstance(value, bool):
                raise TypeError(f"{name} expected to be an int or float. got {value!r}")
            if not isinstance(value, (int, float)):
                raise TypeError(f"{name} must be an int or float value, got {value!r}")
            if not math.isfinite(value):
                raise ValueError(f"{name} should be a finite value, got {value!r}")
            if value <= 0:
                raise ValueError(f"{name} must be > 0, got {value!r}")


@dataclass(frozen=True)
class RunResult:    #no validation required as it is built by the code and not users
    image: str
    limits: Limits
    container_name: str
    exit_code: int | None
    timed_out: bool
    oom_killed: bool | None
    duration_s: float
    output: bytes
    output_bytes_total: int
    truncated: bool
    errors: tuple[str, ...] = ()


def build_run_argv(image: str, argv: list[str], limits: Limits, name: str, use_stdin: bool)-> list[str]:
    """Build the arguments for docker runs"""

    if not isinstance(image, str):
        raise TypeError(f"image must be str, got {image!r}")
    if not image:
        raise ValueError("image name empty")
    if image.startswith("-"):
        raise ValueError("image name must not start with '-' as Docker would parse it as an option.")

    if not isinstance(argv, list):
        raise TypeError(f"argv must be a list, got {argv!r}")
    if not argv:
        raise ValueError(f"argv must contain at least one command, got {argv!r}")
    for i, command in enumerate(argv):
        if not isinstance(command, str):
            raise TypeError(f"argv[{i}] must be str, got {command!r}")

    cmd =  ["docker", "run",
        "--name", name,
        "--label", LABEL,
        "--network", "none",
        "--memory", str(limits.memory_bytes),
        "--memory-swap", str(limits.memory_bytes),
        "--pids-limit", str(limits.pids),
        "--cpus", str(limits.cpus),
        "--user", CONTAINER_USER,
        "--cap-drop", "ALL",
        "--security-opt", "no-new-privileges"
        ]

    if use_stdin:
        cmd.append("-i")

    cmd.append(image)
    cmd += argv

    return cmd


def _truncation_marker(size: int)-> bytes:
    marker = (f"\n[... {size} bytes truncated ...]\n").encode("ascii")
    return marker

def read_capped(stream: BinaryIO, cap: int, chunk_size: int = 65536) -> tuple[bytes, int, bool]:
    """Read and truncate the output to cap size with head and tail components"""

    if chunk_size <= 0:
        raise ValueError(f"chunk_size should be positive integer, got {chunk_size!r}")

    head = bytearray()
    tail = bytearray()
    head_size = cap // 2
    tail_size = cap - head_size
    total_output_size = 0

    while True:
        chunk = stream.read(chunk_size)

        if chunk == b"":
            break

        total_output_size += len(chunk)
        
        if len(head) < head_size:
            remaining = head_size - len(head)
            head += chunk[:remaining]
            tail += chunk[remaining:]
        else:
            tail += chunk
            
        if len(tail) > tail_size:
            tail = tail[-tail_size:]

    if total_output_size <= cap:
        return (bytes(head + tail), total_output_size, False)

    else:
        marker = _truncation_marker(total_output_size-len(head)-len(tail))
        return (bytes(head + marker + tail), total_output_size, True)


def run(image: str, argv: list[str], limits: Limits, stdin_bytes: bytes | None = None) -> RunResult:
    """Run the docker container with the provided image, arguments and the input
    
       exit_code = None and oom_killed = None means the `docker inspect` command failed or the container didn't even start so that there are no fields to inspect"""

    if not isinstance(stdin_bytes, (bytes, type(None))):
        raise TypeError(f"stdin_bytes should be of type 'bytes' or 'None', got {stdin_bytes!r}")

    container_name = new_container_name()
    cmd = build_run_argv(image, argv, limits, container_name, stdin_bytes is not None)
    
    start = time.monotonic()
    try:
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE if stdin_bytes is not None else subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    except FileNotFoundError:
        duration = time.monotonic() - start
        return RunResult(image=image, limits=limits, container_name=container_name, exit_code=None, timed_out=False, oom_killed=None, duration_s=duration, output=b"", output_bytes_total=0, truncated=False, errors=("docker binary not found",))

    timed_out = False
    writer_thread = None
    reader_thread_output = []

    def _append_reader_thread_output()-> None:
        reader_thread_output.append(read_capped(proc.stdout, limits.output_cap_bytes))

    def _write_stdin_bytes_to_proc(proc_stdin, stdin_bytes)-> None:
        try:
            proc_stdin.write(stdin_bytes)
        except BrokenPipeError:
            pass    # container exited before reading all stdin

        try:
            proc_stdin.close()
        except BrokenPipeError:
            pass

    errors: list[str] = []
    try:
        reader_thread = threading.Thread(target=_append_reader_thread_output, daemon=True)
        if stdin_bytes is not None:
            writer_thread = threading.Thread(target=_write_stdin_bytes_to_proc, args=(proc.stdin, stdin_bytes), daemon=True)

        reader_thread.start()
        if writer_thread is not None:
            writer_thread.start()

        try:
            proc.wait(timeout=limits.timeout_s)
        except subprocess.TimeoutExpired:
            timed_out = True
            try:
                subprocess.run(
                    ["docker", "kill", container_name],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=DOCKER_CMD_TIMEOUT_S
                )
            except subprocess.TimeoutExpired:
                pass
            try:
                proc.wait(timeout=DOCKER_CMD_TIMEOUT_S)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=DOCKER_CMD_TIMEOUT_S)

        reader_thread.join()
        if writer_thread is not None:
            writer_thread.join()

        duration = time.monotonic() - start
        oom_killed = None
        container_exit_code = None
        try:
            res = subprocess.run(
                    ["docker", "inspect", "--format", "{{.State.OOMKilled}} {{.State.ExitCode}}", container_name],
                    capture_output=True,
                    timeout=DOCKER_CMD_TIMEOUT_S
                )
            if res.returncode != 0:
                first_line = _first_line(res.stderr)
                errors.append(f"inspect: {first_line}")
            else:
                try:
                    oom_killed, container_exit_code = _parse_inspect_output(res.stdout)
                    if proc.returncode != container_exit_code:
                        errors.append(f"client exited {proc.returncode}, container exited {container_exit_code}")
                except ValueError as e:
                    errors.append(f"inspect: {e}")
        except FileNotFoundError:
            errors.append("inspect: docker binary not found")
        except subprocess.TimeoutExpired:
            errors.append("inspect: timed out")
        
    finally:
        try:
            rm_res = subprocess.run(
                            ["docker", "rm", "-f", container_name],
                            capture_output=True,
                            timeout=DOCKER_CMD_TIMEOUT_S
                        )
            if rm_res.returncode != 0:
                first_line = _first_line(rm_res.stderr)
                errors.append(f"rm: {first_line}")
        except FileNotFoundError:
            errors.append("rm: docker binary not found")
        except subprocess.TimeoutExpired:
            errors.append("rm: timed out")
    
    if not reader_thread_output:
            raise RuntimeError("reader thread produced no result")
    output, total, is_truncated = reader_thread_output[0]
    result = RunResult(image=image, limits=limits, container_name=container_name, exit_code=container_exit_code, timed_out=timed_out, oom_killed=oom_killed, duration_s=duration, output=output, output_bytes_total=total, truncated=is_truncated, errors=tuple(errors))
    return result


def _parse_inspect_output(stdout: bytes)-> tuple[bool, int]:
    fields = stdout.split()
    if len(fields) != 2:
        raise ValueError(f"the output must contain a boolean value and an integer, got {stdout!r}")

    if fields[0] not in (b"true", b"false"):
        raise ValueError(f"the first field in {stdout!r} is {fields[0]}, expected b'true' or b'false'")

    exit_code = int(fields[1])
    return (fields[0]==b"true", exit_code)

def _first_line(data: bytes) -> str:
    if not data:
        return "(no stderr)"
    first_line = data.decode(errors="replace").splitlines()[0]
    return first_line
