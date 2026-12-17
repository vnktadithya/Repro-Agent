from dataclasses import dataclass
from repro_agent.sandbox import RunResult
from repro_agent.runspec import EXIT_CODES
from repro_agent.pytest_results import PytestReport, parse_pytest_output


@dataclass(frozen=True)
class EnvCheckVerdict:
    passed: bool
    bucket: str
    label: str | None # environment / harness
    reason: str
    report: PytestReport | None
    flags: tuple[str, ...]

def classify_env_check(result: RunResult) -> EnvCheckVerdict:
    passed = False
    bucket = ""
    label = None
    reason = ""
    report = None
    flags = []
    if result.truncated:
        flags.append("truncated")

    timed_out = result.timed_out
    oom_killed = result.oom_killed
    exit_code = result.exit_code

    if timed_out:
        if oom_killed:
            flags.append("oom_during_timeout")
        label = "environment"
        reason = f"the time limit is {result.limits.timeout_s:.1f}s and the run duration is {result.duration_s:.1f}s"
        bucket = "timeout"

    elif oom_killed:
        label = "environment"
        reason = f"OutOfMemory with exit code: {exit_code!r}"
        bucket = "memory_kill"

    elif exit_code is None:
        label = "harness"
        reason = "; ".join(result.errors) or "no exit code and no errors recorded"
        bucket = "never_started"

    elif exit_code == 137:
        label = "harness"
        reason = "SIGKILL with no 'timed_out' flag and no 'oom_killed' flag"
        bucket = "unattributed_sigkill"

    elif exit_code in EXIT_CODES:
        label = "environment"
        reason = EXIT_CODES[exit_code]
        bucket = "guard_10__13"

    elif exit_code in (2,3):
        label = "environment"
        reason = "collection or import error" if exit_code == 2 else "pytest internal error"
        bucket = "pytest_2_3"

    elif exit_code in (4,5):
        label = "harness"
        reason = "provided bad argument or missing path" if exit_code == 4 else "no tests collected / repo configuration issue"
        bucket = "pytest_4_5"

    elif exit_code in (0,1):
        output = result.output.decode(encoding="utf-8", errors="replace")
        try:
            report = parse_pytest_output(output)
        except ValueError as e:
            reason = str(e)
            report = None

        if report is None:
            label = "harness"
            bucket = "parser_error"

        elif report.counts is None:
            label = "harness"
            reason = f"no pytest summary line, exited with code: {exit_code!r}"
            bucket = "no_summary"

        else: 
            passed_entries = sum(1 for status, _ in report.results if status == "PASSED")
            passed_count_summary_line = report.counts.get("passed", 0)

            if passed_entries != passed_count_summary_line:
                flags.append("passed_count_mismatch")

            if passed_count_summary_line >= 1:
                passed = True
                bucket = "passed"
                reason = f"passed: {passed_count_summary_line!r}, exit_code: {exit_code!r}"
            else:
                label = "environment"
                bucket = "0_passed"
                if exit_code == 0:
                    reason = "all skipped"
                else:
                    reason = f"0 passed with exit code: {exit_code!r}"

    else:
        label = "harness"
        bucket = "unknown"
        reason = f"unexpected exit code: {exit_code}"

    verdict = EnvCheckVerdict(passed=passed, bucket=bucket, label=label, reason=reason, report=report, flags=tuple(flags))
    return verdict