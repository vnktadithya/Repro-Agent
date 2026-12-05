# Serves a frozen eval set to the agent and to the grader.
#
# Each instance comes back as two views:
#   agent   only AGENT_FIELDS: what a maintainer has when the issue arrives.
#   grader  the gold fix, the gold tests and the test lists used for scoring.
# Every other dataset field is dropped: the rest carry the answer, post-issue
# discussion or pre-retrieved code. The agent view is built by picking the
# allowlisted fields, never by removing known-bad ones, so a field the dataset
# adds later cannot reach the agent.
#
# Check a version end to end with `python -m evals.load --check v1`.
import argparse
import json
import re
import sys
from collections import Counter
from hashlib import sha256
from pathlib import Path

from evals.hf import load_split
from evals.ids import normalized_sha256, read_ids

SETS_DIR = Path(__file__).resolve().parent / "sets"

AGENT_FIELDS = ("instance_id", "repo", "base_commit", "problem_statement", "version", "created_at")
GRADER_FIELDS = ("patch", "test_patch", "FAIL_TO_PASS", "PASS_TO_PASS", "environment_setup_commit")
# Stored in the dataset as JSON strings, e.g. '["tests/test_x.py::test_y"]'.
JSON_LIST_FIELDS = ("FAIL_TO_PASS", "PASS_TO_PASS")

# Our split name -> (ID file, key in the manifest that names the dataset split).
SPLITS = {
    "dev": ("dev20.txt", "dev_split"),
    "heldout": ("heldout.txt", "heldout_split"),
}


class EvalSetError(Exception):
    """The eval set on disk or the pinned dataset is not what the manifest says."""


def read_manifest(version, sets_dir=SETS_DIR):
    if not re.fullmatch(r"v\d+", version):
        raise EvalSetError(f"version must look like v1, v2, ...: {version!r}")
    path = sets_dir / version / "manifest.json"
    if not path.is_file():
        raise EvalSetError(f"{path} does not exist: eval set {version} has not been drawn")
    manifest = json.loads(path.read_text(encoding="utf-8"))
    # A folder copied to a new version without a new draw would otherwise
    # load as the new version with the old version's data.
    if manifest["version"] != version:
        raise EvalSetError(f"{path} is the manifest of {manifest['version']!r}, not {version!r}")
    return manifest


def read_split_ids(version, split, manifest, sets_dir=SETS_DIR):
    """Read the split's ID file and check its hash and count against the manifest."""
    if split not in SPLITS:
        raise EvalSetError(f"split must be one of {sorted(SPLITS)}: {split!r}")
    file_name, _ = SPLITS[split]
    path = sets_dir / version / file_name
    if not path.is_file():
        raise EvalSetError(f"{path} does not exist")

    actual_sha = normalized_sha256(path.read_bytes().decode("utf-8"))
    expected_sha = manifest["id_files_sha256_normalized"][file_name]
    if actual_sha != expected_sha:
        raise EvalSetError(f"{version}/{file_name} sha256 is {actual_sha}, manifest says {expected_sha}")

    try:
        ids = read_ids(path)
    except ValueError as e:
        raise EvalSetError(str(e)) from e
    expected_count = manifest["counts"][split]
    if len(ids) != expected_count:
        raise EvalSetError(f"{version}/{file_name} has {len(ids)} IDs, manifest says {expected_count}")
    return ids


def make_instance(row):
    agent = {field: row[field] for field in AGENT_FIELDS}
    grader = {field: row[field] for field in GRADER_FIELDS}
    for field in JSON_LIST_FIELDS:
        if not isinstance(grader[field], str):
            raise EvalSetError(f"{row['instance_id']}: {field} is not a JSON string")
        tests = json.loads(grader[field])
        if not isinstance(tests, list) or not all(isinstance(t, str) for t in tests):
            raise EvalSetError(f"{row['instance_id']}: {field} is not a JSON list of test names")
        grader[field] = tests
    return {"agent": agent, "grader": grader}


def build_instances(ids, rows):
    """One instance per ID, in ID-file order. Every ID must appear exactly once in rows."""
    field_names = sorted(set().union(*(row.keys() for row in rows)))
    missing_fields = [f for f in AGENT_FIELDS + GRADER_FIELDS if f not in field_names]
    if missing_fields:
        raise EvalSetError(f"the dataset has no field(s) {missing_fields}")

    counts = Counter(row["instance_id"] for row in rows)
    missing = [i for i in ids if counts[i] == 0]
    duplicated = [i for i in ids if counts[i] > 1]
    if missing or duplicated:
        raise EvalSetError(f"at the pinned revision: missing IDs {missing}, IDs present more than once {duplicated}")

    rows_by_id = {row["instance_id"]: row for row in rows}
    return [make_instance(rows_by_id[i]) for i in ids], field_names


def _load(version, split, sets_dir, fetch):
    manifest = read_manifest(version, sets_dir)
    ids = read_split_ids(version, split, manifest, sets_dir)
    source = manifest["datasets"]["swe_bench_lite"]
    _, split_key = SPLITS[split]
    rows = [dict(row) for row in fetch(source["name"], source["revision"], source[split_key])]
    instances, field_names = build_instances(ids, rows)
    return instances, field_names, manifest


def load(version, split, *, sets_dir=SETS_DIR, fetch=load_split):
    """Load split `dev` or `heldout` of eval set `version`.

    The dataset name, revision and split come from the version's manifest,
    so each version keeps reading exactly the data it was drawn from.
    `sets_dir` and `fetch` exist so the tests can use fixtures instead of the
    network.
    """
    instances, _, _ = _load(version, split, sets_dir, fetch)
    return instances


def draw_input_problems(version, manifest, sets_dir=SETS_DIR):
    """Compare the draw's inputs with the hashes recorded when the set was drawn.

    The split ID files are checked when each split is loaded; this covers the
    other ID files in the manifest (the eligible list) and the filter file.
    The filter file is an upstream copy, so it is compared by its raw bytes.
    """
    version_dir = sets_dir / version
    split_files = {file_name for file_name, _ in SPLITS.values()}
    problems = []
    for file_name, expected_sha in manifest["id_files_sha256_normalized"].items():
        if file_name in split_files:
            continue
        path = version_dir / file_name
        if not path.is_file():
            problems.append(f"{version}/{file_name} does not exist")
            continue
        actual_sha = normalized_sha256(path.read_bytes().decode("utf-8"))
        if actual_sha != expected_sha:
            problems.append(f"{version}/{file_name} sha256 is {actual_sha}, manifest says {expected_sha}")

    filter_path = version_dir / manifest["filter"]["file"]
    expected_sha = manifest["filter"]["sha256_raw_bytes"]
    if not filter_path.is_file():
        problems.append(f"{version}/{filter_path.name} does not exist")
    else:
        actual_sha = sha256(filter_path.read_bytes()).hexdigest()
        if actual_sha != expected_sha:
            problems.append(f"{version}/{filter_path.name} raw sha256 is {actual_sha}, manifest says {expected_sha}")
    return problems


def check(version, *, sets_dir=SETS_DIR, fetch=load_split):
    """Load both splits, check the draw's inputs, print what was found, and return 0 for OK or 1 for FAIL."""
    try:
        manifest = read_manifest(version, sets_dir)
    except EvalSetError as e:
        print(f"FAIL: {e}")
        print("FAIL")
        return 1

    failed = False
    for problem in draw_input_problems(version, manifest, sets_dir):
        print(f"draw inputs: FAIL: {problem}")
        failed = True

    loaded_ids = {}
    for split in SPLITS:
        try:
            instances, field_names, _ = _load(version, split, sets_dir, fetch)
        except EvalSetError as e:
            print(f"{split}: FAIL: {e}")
            failed = True
            continue
        loaded_ids[split] = {inst["agent"]["instance_id"] for inst in instances}
        source = manifest["datasets"]["swe_bench_lite"]
        _, split_key = SPLITS[split]
        print(f"{split}: {len(instances)} instances from {source['name']}@{source['revision']} split {source[split_key]}")
        print(f"  dataset fields: {field_names}")

    if len(loaded_ids) == len(SPLITS):
        overlap = sorted(loaded_ids["dev"] & loaded_ids["heldout"])
        if overlap:
            print(f"FAIL: dev and heldout overlap: {overlap}")
            failed = True

    # A zsb mismatch is a recorded fact about v1, not a loading failure, so it
    # is printed here but does not turn the result into FAIL.
    cross_check = manifest["zsb_cross_check"]
    if cross_check["match"]:
        print(f"zsb cross-check (manifest): exact match ({cross_check['zsb_rows']} zsb rows)")
    else:
        print(f"zsb cross-check (manifest): MISMATCH ({cross_check['zsb_rows']} zsb rows)")
        print(f"  only in heldout: {cross_check['only_in_heldout']}")
        print(f"  only in zsb: {cross_check['only_in_zsb']}")
        print(f"  duplicated in zsb: {cross_check['duplicated_in_zsb']}")

    print("FAIL" if failed else "OK")
    return 1 if failed else 0


def main():
    parser = argparse.ArgumentParser(prog="python -m evals.load")
    parser.add_argument("--check", metavar="VERSION", required=True, help="eval set version to check, e.g. v1")
    args = parser.parse_args()
    sys.exit(check(args.check))


if __name__ == "__main__":
    main()
