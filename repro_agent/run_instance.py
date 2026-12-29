import uuid
from dataclasses import dataclass
from repro_agent.sandbox import Limits, RunResult, run
from repro_agent.run_record import RunRecord, read_run
from repro_agent.runspec import build_test_run

@dataclass(frozen=True)
class SingleRun:
    marker: str
    record: RunRecord
    result:  RunResult

def run_once(repo: str, image: str, targets: list[str], gold_patch: bytes | None,
             test_patch: bytes | None, limits: Limits) -> SingleRun:
    
    side = "agent" if test_patch is not None else "base"
    marker = uuid.uuid4().hex
    gold_size = len(gold_patch) if gold_patch is not None else None
    test_size = len(test_patch) if test_patch is not None else None
    script = build_test_run(repo=repo, targets=targets, gold_size=gold_size, test_size=test_size, marker=marker)
    stdin = (gold_patch or b"") + (test_patch or b"")
    stdin_bytes = stdin or None
    result = run(image=image, argv=["bash", "-c", script], limits=limits, stdin_bytes=stdin_bytes)
    record = read_run(result=result, marker=marker, side=side)

    return SingleRun(marker=marker, record=record, result=result)
