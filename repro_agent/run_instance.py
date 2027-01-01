import uuid
from dataclasses import dataclass
from repro_agent.sandbox import Limits, RunResult, run
from repro_agent.run_record import RunRecord, read_run
from repro_agent.runspec import build_test_run
from repro_agent.agent_patch import AgentPatch, read_agent_patch
from repro_agent.fail_to_pass import SwtVerdict, status_map, transitions, swt_verdict

@dataclass(frozen=True)
class SingleRun:
    marker: str
    record: RunRecord
    result:  RunResult

@dataclass(frozen=True)
class InstanceRun:
    patch: AgentPatch | None
    runs: dict[str, SingleRun]      # "agent_pre", "agent_post", "base_pre", "base_post", ...
    verdict: SwtVerdict | None      # None = no verdict, counts as not resolved
    reason: str | None              # why there is no verdict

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


def run_instance(repo: str, image: str, agent_patch: bytes, gold_patch: bytes, limits: Limits) -> InstanceRun:
    try:
        patch = read_agent_patch(agent_patch)
    except ValueError:
        return InstanceRun(patch=None, runs={}, verdict=None, reason="unreadable patch")

    if not patch.targets:
        return InstanceRun(patch=patch, runs={}, verdict=None, reason="no test files")
    
    base_pre = run_once(repo=repo, image=image, targets=list(patch.targets), gold_patch=None, test_patch=None, limits=limits)
    base_post = run_once(repo=repo, image=image, targets=list(patch.targets), gold_patch=gold_patch, test_patch=None, limits=limits)
    agent_pre = run_once(repo=repo, image=image, targets=list(patch.targets), gold_patch=None, test_patch=agent_patch, limits=limits)
    agent_post = run_once(repo=repo, image=image, targets=list(patch.targets), gold_patch=gold_patch, test_patch=agent_patch, limits=limits)
    runs = {"base_pre": base_pre,
            "base_post": base_post,
            "agent_pre": agent_pre,
            "agent_post": agent_post}

    if patch.needs_second_base:
        base2_pre = run_once(repo=repo, image=image, targets=list(patch.existing), gold_patch=None, test_patch=None, limits=limits)
        base2_post = run_once(repo=repo, image=image, targets=list(patch.existing ), gold_patch=gold_patch, test_patch=None, limits=limits)
        runs["base2_pre"] = base2_pre
        runs["base2_post"] = base2_post

    if any(single_run.record.reason is not None for single_run in (base_pre, base_post, agent_pre, agent_post)):
        return InstanceRun(patch=patch, runs=runs, verdict=None, reason="labelled run")

    base_pre_status_map = status_map(base_pre.record.report.results)
    base_post_status_map = status_map(base_post.record.report.results)
    agent_pre_status_map = status_map(agent_pre.record.report.results)
    agent_post_status_map = status_map(agent_post.record.report.results)

    base_transitions = transitions(base_pre_status_map, base_post_status_map)
    agent_transitions = transitions(agent_pre_status_map, agent_post_status_map)

    verdict = swt_verdict(pred=agent_transitions, base=base_transitions)

    return InstanceRun(patch=patch, runs=runs, verdict=verdict, reason=None)
