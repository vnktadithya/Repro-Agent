from dataclasses import dataclass
from repro_agent.sandbox import RunResult
from repro_agent.pytest_results import PytestReport, FailureRecord, read_failures, parse_pytest_output
from repro_agent.runspec import EXIT_CODES, PATCH_EXIT_CODES


@dataclass(frozen=True)
class RunRecord:
    graded: bool
    reason: str | None
    blame: str | None
    report: PytestReport | None
    failures: tuple[FailureRecord, ...] | None
    flags: tuple[str, ...]


def _blame(reason, side) -> str:
    harness_reasons = list(EXIT_CODES.values()) + ["never started", "output truncated", PATCH_EXIT_CODES[14]]
    if side == "base" or reason in harness_reasons:
        return "harness"
    elif reason in (PATCH_EXIT_CODES[15], "target file not usable"):
        return "agent"
    else:
        return "unclear"

def _labelled(reason, side) -> RunRecord:
    blame = _blame(reason, side)
    return RunRecord(graded=False, reason=reason, blame=blame, report=None, failures=None, flags=())



def read_run(result: RunResult, marker: str, side: str) -> RunRecord:
    if side not in ("agent", "base"):
        raise ValueError(f"expected to be either 'agent' side or 'base' side, got {side!r}")
    
    output = result.output.decode(encoding="utf-8", errors="replace")
    text, found, xml = output.partition(f"\n{marker}\n")

    if result.timed_out:
        return _labelled("timeout", side)
    elif result.oom_killed:
        return _labelled("memory kill", side)
    elif result.exit_code is None:
        return _labelled("never started", side)
    elif result.truncated:
        return _labelled("output truncated", side)
    elif found == "":
        exit_codes = EXIT_CODES | PATCH_EXIT_CODES
        return _labelled(exit_codes.get(result.exit_code, "stopped early"), side)

    try:
        report = parse_pytest_output(text)
    except ValueError:
        return _labelled("unreadable summary", side)

    if report.counts is None:
        return _labelled("no summary line", side)
    elif result.exit_code == 3:
        return _labelled("pytest internal error", side)
    elif result.exit_code == 4 and side == "agent":
        return _labelled("target file not usable", side)
    elif result.exit_code not in (0,1,2,4,5):
        return _labelled("unexpected exit code", side)

    flags = []
    failed_status = any(status == "FAILED" for status, _ in report.results)
    error_status = any(status == "ERROR" for status, _ in report.results)
    if (result.exit_code == 0 and (failed_status or error_status)) or (result.exit_code == 1 and not (failed_status or error_status)):
        flags.append("exit_code_mismatch")

    try:
        failures = read_failures(xml)
    except ValueError:
        failures = None
        flags.append("xml_unreadable")

    return RunRecord(graded=True, reason=None, blame=None, report=report, failures=failures, flags=tuple(flags))
