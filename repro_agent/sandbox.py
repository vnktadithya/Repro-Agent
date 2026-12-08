"""run one command in a fresh isolated container, inspect the result and removes the container at the end.
   The security controls(non-root user, caps dropped, network off, no-new-privileges) are fixed by the sandbox.
   The sandbox knows nothing about the repo or the code it is going to run.
   The caller handovers the image, commands, stdin and limits to the sandbox"""

from dataclasses import dataclass
import math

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
                raise TypeError(f"{name} expected to be an int or float. got {value}")
            if not isinstance(value, int):
                raise TypeError(f"{name} must be an int value")
            if value <= 0:
                raise ValueError(f"{name} must be > 0, got {value!r}")

        for name in float_fields:
            value = getattr(self, name)
            if isinstance(value, bool):
                raise TypeError(f"{name} expected to be an int or float. got {value}")
            if not isinstance(value, (int, float)):
                raise TypeError(f"{name} must be an int or float value")
            if not math.isfinite(value):
                raise ValueError(f"{name} should be a finite value")         
            if value <= 0:
                raise ValueError(f"{name} must be > 0, got {value!r}")