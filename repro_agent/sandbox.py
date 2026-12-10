"""Run one command in a fresh isolated container, inspect the result and remove the container at the end.

The security controls (non-root user, caps dropped, network off, no-new-privileges) are fixed by the sandbox.
The sandbox knows nothing about the repo or the code it is going to run.
The caller hands over the image, commands, stdin and limits to the sandbox.
"""

import math
import uuid
import io
from typing import BinaryIO
from dataclasses import dataclass

CONTAINER_USER = "1000:1000"
LABEL = "repro-agent=1"
NAME_PREFIX = "repro-"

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
    oom_killed: bool
    duration_s: float
    output: bytes
    output_bytes_total: int
    truncated: bool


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