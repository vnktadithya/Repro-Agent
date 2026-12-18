"""Run the environment check on every instance of an eval split, in the sandbox.

For each instance: resolve its image, run the test files its PR touches at the
pre-fix commit, and classify the result.

Writes to evals/results/:
- <stamp>/<instance_id>.out: the raw pytest output of each instance
- <stamp>.json: one row per instance plus the summary

An instance that raises becomes a harness row in the JSON; it never stops the
run or changes the exit code. Exits 2 only when Docker is unreachable or --only
matches no instance; otherwise 0.

Usage: python -m evals.env_check_run <version> [--only <instance_id>]
"""

import subprocess
import json
from datetime import datetime, timezone
from collections import Counter
from pathlib import Path
from argparse import ArgumentParser
from dataclasses import asdict
from repro_agent.sandbox import RunResult, Limits, run
from repro_agent.images import image_id, resolve
from repro_agent.runspec import build_env_check, env_check_targets
from repro_agent.env_check import EnvCheckVerdict, classify_env_check
from evals.load import load

ROW_KEYS = ("instance_id", "repo", "image", "image_id", "targets", "output_file", "exit_code", "timed_out", "oom_killed", "duration_s", "output_bytes_total", "truncated", "errors", "passed", "bucket", "label", "reason", "flags", "counts")
RESULTS_DIR = Path(__file__).resolve().parent / "results"
LIMITS = Limits(memory_bytes=4 * 2**30, pids=512, cpus=2.0, timeout_s=900.0, output_cap_bytes=8 * 2**20)
SPLIT = "dev"

def verdict_row(instance_id, repo, tag, image_id, targets, result: RunResult, verdict: EnvCheckVerdict, output_file) -> dict:
    row = dict.fromkeys(ROW_KEYS)

    row.update(instance_id = instance_id,
               repo = repo,
               image = tag,
               image_id = image_id,
               targets = list(targets),
               output_file = output_file,
               exit_code = result.exit_code,
               timed_out = result.timed_out,
               oom_killed = result.oom_killed,
               duration_s = result.duration_s,
               output_bytes_total = result.output_bytes_total,
               truncated = result.truncated,
               errors = list(result.errors),
               passed = verdict.passed,
               bucket = verdict.bucket,
               label = verdict.label,
               reason = verdict.reason,
               flags = list(verdict.flags))

    if verdict.report is not None:
        row.update(counts = verdict.report.counts)

    return row

def error_row(instance_id, repo, exc) -> dict:
    row = dict.fromkeys(ROW_KEYS)

    row.update(instance_id = instance_id,
               repo = repo,
               passed = False,
               label = "harness",
               bucket = "exception",
               reason = f"{type(exc).__name__}: {exc}")

    return row

def summarize(rows, total) -> dict:

    if total < 1:
        raise ValueError("expected total to be >= 1")
    if len(rows) != total:
        raise ValueError(f"{len(rows)!r} rows for {total!r} instances")

    passed = sum(1 for row in rows if row["passed"])
    by_bucket = dict(Counter(row["bucket"] for row in rows))
    by_label = dict(Counter(row["label"] for row in rows if row["label"] is not None))
    by_flag = dict(Counter(flag for row in rows if row["flags"] is not None for flag in row["flags"]))
    docker_errors = [{"instance_id": row["instance_id"], "error": error} for row in rows if row["errors"] is not None for error in row["errors"]]
    duration_s  = sum(row["duration_s"] for row in rows if row["duration_s"] is not None)
    summary = {"total": total,
               "passed": passed,
               "share": passed / total,
               "by_bucket": by_bucket,
               "by_label": by_label,
               "by_flag": by_flag,
               "docker_errors": docker_errors,
               "duration_s": duration_s}

    return summary

def run_instance(instance, limits, out_dir) -> dict:
    instance_id = instance["agent"]["instance_id"]
    repo = instance["agent"]["repo"]
    test_patch = instance["grader"]["test_patch"]
    tag = resolve(instance_id)
    img_id = image_id(tag)
    targets = env_check_targets(test_patch)
    cmd = build_env_check(repo, targets)
    run_result = run(tag, ["bash", "-c", cmd], limits)
    output_file = out_dir / f"{instance_id}.out"
    output_file.write_bytes(run_result.output)
    verdict = classify_env_check(run_result)
    
    return verdict_row(instance_id=instance_id, repo=repo, tag=tag, image_id=img_id, targets=targets, result=run_result, verdict=verdict, output_file=f"{out_dir.name}/{instance_id}.out")

def main(argv=None) -> int:
    parser = ArgumentParser()
    parser.add_argument("version")
    parser.add_argument("--only")
    args = parser.parse_args(argv)
    version = args.version
    only = args.only
    try:
        p = subprocess.run(["docker", "info"],
                            capture_output=True,
                            text=True,
                            timeout=30
                            )
        sha = subprocess.run(["git", "rev-parse", "HEAD"],
                             capture_output=True,
                             text=True,
                             check=True).stdout.strip()
        dirty = subprocess.run(["git", "status", "--porcelain"], capture_output=True, text=True).stdout.strip() != ""
    except (FileNotFoundError, subprocess.TimeoutExpired, subprocess.CalledProcessError) as e:
        print(str(e))
        return 2

    if p.returncode != 0:
        print(p.stderr.strip())
        return 2

    started_at = datetime.now(timezone.utc).isoformat()
    local_time = datetime.now().strftime("%Y%m%d-%H%M%S")
    stamp = f"env_check_{version}_{SPLIT}_{local_time}"
    instances = load(version, SPLIT)
    if only is not None:
        instances = [instance for instance in instances if instance["agent"]["instance_id"] == only]
        if instances == []:
            print(f"Instance ID: {only!r} not found!")
            return 2

    out_dir = RESULTS_DIR / stamp
    out_dir.mkdir(parents=True)
    rows = []
    for instance in instances:
        instance_id = instance["agent"]["instance_id"]
        repo = instance["agent"]["repo"]
        try:
            row = run_instance(instance, LIMITS, out_dir)
        except Exception as exc:
            row = error_row(instance_id=instance_id, repo=repo, exc = exc)

        rows.append(row)
        print(f"Instance ID: {instance_id}, bucket: {row['bucket']}, reason: {row['reason']}")

    summary = summarize(rows, len(instances))
    summary.update(version = version,
                   split = SPLIT,
                   commit = sha,
                   only = only,
                   dirty = dirty,
                   started_at = started_at,
                   limits = asdict(LIMITS))

    results_json = RESULTS_DIR / f"{stamp}.json"
    obj = {"summary": summary, "rows": rows}
    results_json.write_text(json.dumps(obj, indent=2) + "\n")
    passed = summary["passed"]
    total = summary["total"]
    print(f"{passed}/{total} passed ({passed/total:.0%})")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
