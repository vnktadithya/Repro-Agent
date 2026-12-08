"""run one command in a fresh isolated container, inspect the result and remove the container at the end.

The security controls(non-root user, caps dropped, network off, no-new-privileges) are fixed by the sandbox.
The sandbox knows nothing about the repo or the code it is going to run.
The caller hands over the image, commands, stdin and limits to the sandbox
"""

import math
import uuid
from dataclasses import dataclass

CONTAINER_USER = "1000:1000"
LABEL = "repro-agent=1"
NAME_PREFIX = "repro-"

def new_container_name():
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

    