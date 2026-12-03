#!/usr/bin/env python3
"""Compare run-1 env/instance image hashes with the hashes a swt-bench checkout computes now.

For each instance dir under --runlogs, rebuild ExecSpec from exec_spec.json (dataclass fields
only) using the harness at --harness, compute env_hash and instance_hash, and compare them with
run 1 as recorded in --envmap (ENV_prepare, or ENV_runlog when that is "-"; INST_hash, where "-"
means unknown).

Note: env_hash for specs with packages == "requirements.txt" fetches the requirements file from
GitHub, so this needs network access.
"""
import argparse
import dataclasses
import json
import os
import sys
from pathlib import Path


def parse_args():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--harness", required=True, help="swt-bench checkout to import src.exec_spec from")
    ap.add_argument(
        "--runlogs",
        default="~/scratch/swt-bench/run_instance_swt_logs/gold-dev23-1/pred_pre__gold",
        help="directory with one subdirectory per instance, each holding exec_spec.json",
    )
    ap.add_argument("--envmap", default="~/kc_capture/env_map.txt", help="run-1 env map table")
    return ap.parse_args()


def read_envmap(path):
    lines = [l for l in Path(path).read_text().splitlines() if l.strip()]
    header = lines[0].split()
    for col in ("ID", "VER", "ENV_prepare", "ENV_runlog", "INST_hash"):
        if col not in header:
            raise ValueError(f"{path}: missing column {col!r} in header {header}")
    rows = {}
    for line in lines[1:]:
        cells = line.split()
        if len(cells) != len(header):
            raise ValueError(f"{path}: expected {len(header)} columns, got {len(cells)}: {line!r}")
        row = dict(zip(header, cells))
        if row["ID"] in rows:
            raise ValueError(f"{path}: duplicate instance {row['ID']!r}")
        env = row["ENV_prepare"] if row["ENV_prepare"] != "-" else row["ENV_runlog"]
        rows[row["ID"]] = {"version": row["VER"], "env": env, "inst": row["INST_hash"]}
    return rows


def main():
    args = parse_args()
    harness = Path(os.path.expanduser(args.harness)).resolve()
    runlogs = Path(os.path.expanduser(args.runlogs))
    envmap = read_envmap(os.path.expanduser(args.envmap))

    sys.path.insert(0, str(harness))
    from src.exec_spec import ExecSpec  # noqa: E402
    import src.exec_spec

    if not Path(src.exec_spec.__file__).resolve().is_relative_to(harness):
        raise RuntimeError(f"imported src.exec_spec from {src.exec_spec.__file__}, not from {harness}")

    field_names = {f.name for f in dataclasses.fields(ExecSpec)}
    inst_dirs = sorted(d for d in runlogs.iterdir() if d.is_dir())
    if not inst_dirs:
        raise RuntimeError(f"no instance directories in {runlogs}")

    rows = []
    for d in inst_dirs:
        raw = json.loads((d / "exec_spec.json").read_text())
        spec = ExecSpec(**{k: v for k, v in raw.items() if k in field_names})
        if spec.instance_id != d.name:
            raise ValueError(f"{d}: exec_spec.json instance_id is {spec.instance_id!r}")
        if spec.instance_id not in envmap:
            raise KeyError(f"{spec.instance_id} not in {args.envmap}")
        run1 = envmap[spec.instance_id]
        if run1["version"] != spec.version:
            raise ValueError(f"{spec.instance_id}: env map version {run1['version']!r} != spec version {spec.version!r}")
        env_now, inst_now = spec.env_hash, spec.instance_hash
        env_state = "SAME" if run1["env"] == env_now else "CHANGED"
        if run1["inst"] == "-":
            inst_state = "UNKNOWN"
        else:
            inst_state = "SAME" if run1["inst"] == inst_now else "CHANGED"
        rows.append((spec.instance_id, spec.version, run1["env"], env_now, env_state,
                     run1["inst"], inst_now, inst_state))

    missing = sorted(set(envmap) - {r[0] for r in rows})
    if missing:
        raise KeyError(f"in env map but not in {runlogs}: {missing}")

    header = ("instance_id", "version", "env_hash_run1", "env_hash_now", "env",
              "inst_hash_run1", "inst_hash_now", "inst")
    widths = [max(len(str(r[i])) for r in rows + [header]) for i in range(len(header))]
    for r in [header] + rows:
        print("  ".join(str(c).ljust(w) for c, w in zip(r, widths)).rstrip())
    print()
    print(f"{len(rows)} instances; env CHANGED: {sum(r[4] == 'CHANGED' for r in rows)}; "
          f"inst CHANGED: {sum(r[7] == 'CHANGED' for r in rows)}; "
          f"inst UNKNOWN: {sum(r[7] == 'UNKNOWN' for r in rows)}")


if __name__ == "__main__":
    main()
