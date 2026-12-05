# Draws eval set v1 and freezes it.
#
# Run once, as `python -m evals.sets.v1.draw`. One run writes dev20.txt,
# heldout.txt and manifest.json together, and it refuses to run if any of the
# three already exists: v1 never changes after its first commit, and any
# change is a new version, v2.
#
# Inputs, both in this folder:
#   swt_filter_lite.txt  copied from swt-bench dataset/filter_cases_lite.txt at
#                        be12d4c: the SWE-bench Lite test instances that
#                        SWT-Bench Lite drops. Checked by its raw-byte sha256.
#   eligible_dev23.txt   the 23 dev instances that were gold-valid and agreed
#                        across runs in kill_criteria/evidence/gold-2026-12-04/
#                        gold_check_r2r3.txt.
#
# Nothing here depends on time, randomness or the machine, so two runs on the
# same inputs write identical bytes.
import json
import sys
from collections import Counter
from hashlib import sha256
from pathlib import Path

from evals.hf import (
    SWE_BENCH_LITE,
    SWE_BENCH_LITE_REVISION,
    SWT_BENCH_LITE_ZSB,
    SWT_BENCH_LITE_ZSB_REVISION,
    load_split,
)
from evals.ids import id_lines, ids_text, normalized_sha256, read_ids

V1_DIR = Path(__file__).resolve().parent
REPO_DIR = V1_DIR.parents[2]

FILTER_FILE = V1_DIR / "swt_filter_lite.txt"
FILTER_SHA256 = "d88e9ecfc5ab4f68cb961cea90bf54ddcd7d8af58b77c15e7def8a5b2fd00f2b"
FILTER_SOURCE = "swt-bench dataset/filter_cases_lite.txt at be12d4c"

ELIGIBLE_FILE = V1_DIR / "eligible_dev23.txt"
DEV_FILE = V1_DIR / "dev20.txt"
HELDOUT_FILE = V1_DIR / "heldout.txt"
MANIFEST_FILE = V1_DIR / "manifest.json"

SEED = 20261204
METHOD = 'key = sha256(f"{seed}:{instance_id}") as hex; sort eligible IDs by key ascending; keep the first 20'

ELIGIBLE_COUNT = 23
DEV_COUNT = 20
HELDOUT_COUNT = 276

GOLD_EVIDENCE_DIR = "kill_criteria/evidence/gold-2026-12-04"
# harness_commit 42cea99 exists only on the machine that ran the gold checks.
# Anyone can rebuild the same harness from the public upstream commit plus the
# pins patch; harness_tree is the git tree of that result, equal to 42cea99's.
GOLD_EVIDENCE = {
    "harness_commit": "42cea99",
    "harness_upstream": "logic-star-ai/swt-bench be12d4c",
    "harness_patch": "kill_criteria/pins/swt-bench_be12d4c_dev23-pins.patch",
    "harness_tree": "0e9905c6d8dbd08e491f7b90641719dea2e9582d",
    "runs": ["gold-dev23-2", "gold-dev23-3", "gold-dev23-cache11"],
    "files": [
        # The gold check: gold-valid in every run and agreement across runs.
        f"{GOLD_EVIDENCE_DIR}/gold_check_r2r3.txt",
        f"{GOLD_EVIDENCE_DIR}/gold_check_cache11_r2r3.txt",
        f"{GOLD_EVIDENCE_DIR}/gold.gold-dev23-2.json",
        f"{GOLD_EVIDENCE_DIR}/gold.gold-dev23-3.json",
        f"{GOLD_EVIDENCE_DIR}/gold.gold-dev23-cache11.json",
        f"{GOLD_EVIDENCE_DIR}/gold-dev23-2.log",
        f"{GOLD_EVIDENCE_DIR}/gold-dev23-3.log",
        f"{GOLD_EVIDENCE_DIR}/gold-dev23-cache11.log",
        # The suite ran at the pre-fix commit (kill criterion 2).
        f"{GOLD_EVIDENCE_DIR}/check_run2.txt",
        f"{GOLD_EVIDENCE_DIR}/check_run3.txt",
        f"{GOLD_EVIDENCE_DIR}/check_run_cache11.txt",
        # The scripts that produced the two checks above.
        f"{GOLD_EVIDENCE_DIR}/gold_check.py",
        f"{GOLD_EVIDENCE_DIR}/check_run.py",
    ],
}


def draw_key(seed, instance_id):
    return sha256(f"{seed}:{instance_id}".encode("utf-8")).hexdigest()


def select_dev(eligible, seed, size):
    """Rank the eligible IDs by their draw key and split off the first `size`.

    Returns (selected, unused), each sorted by instance_id. The key is a hash
    of the seed and the ID alone, so an instance's rank does not depend on
    which other instances are eligible.
    """
    ranked = sorted(eligible, key=lambda instance_id: draw_key(seed, instance_id))
    return sorted(ranked[:size]), sorted(ranked[size:])


def stop(message, **id_lists):
    print(f"STOP: {message}", file=sys.stderr)
    for name, ids in id_lists.items():
        print(f"  {name} ({len(ids)}):", file=sys.stderr)
        for instance_id in ids:
            print(f"    {instance_id}", file=sys.stderr)
    sys.exit(1)


def split_ids(dataset, revision, split):
    return list(load_split(dataset, revision, split)["instance_id"])


def check_eligible_against_dev(eligible, dev_split_ids):
    """Every eligible ID appears exactly once in the dev split, and the two ID sets are equal."""
    only_in_eligible = sorted(set(eligible) - set(dev_split_ids))
    only_in_dev_split = sorted(set(dev_split_ids) - set(eligible))
    duplicated_in_dev_split = sorted(i for i, n in Counter(dev_split_ids).items() if n > 1)
    if only_in_eligible or only_in_dev_split or duplicated_in_dev_split:
        stop(
            f"{ELIGIBLE_FILE.name} does not match the dev split of {SWE_BENCH_LITE}@{SWE_BENCH_LITE_REVISION}",
            only_in_eligible=only_in_eligible,
            only_in_dev_split=only_in_dev_split,
            duplicated_in_dev_split=duplicated_in_dev_split,
        )


def zsb_cross_check(heldout, zsb_ids):
    """Compare our held-out set with the zsb test split. A mismatch is recorded, never fixed."""
    return {
        "match": sorted(zsb_ids) == heldout,
        "zsb_rows": len(zsb_ids),
        "only_in_heldout": sorted(set(heldout) - set(zsb_ids)),
        "only_in_zsb": sorted(set(zsb_ids) - set(heldout)),
        "duplicated_in_zsb": sorted(i for i, n in Counter(zsb_ids).items() if n > 1),
    }


def main():
    existing = [p.name for p in (DEV_FILE, HELDOUT_FILE, MANIFEST_FILE) if p.exists()]
    if existing:
        stop("v1 is already drawn; a change is a new version (v2), not a re-draw", existing=existing)

    # The filter file is an upstream copy, so it is pinned by its raw bytes,
    # not by the normalized hash we use for our own ID files.
    filter_sha = sha256(FILTER_FILE.read_bytes()).hexdigest()
    if filter_sha != FILTER_SHA256:
        stop(f"{FILTER_FILE.name} sha256 is {filter_sha}, expected {FILTER_SHA256}")
    filtered = id_lines(FILTER_FILE.read_bytes().decode("utf-8"))
    duplicated_in_filter = sorted(i for i, n in Counter(filtered).items() if n > 1)
    if duplicated_in_filter:
        stop(f"{FILTER_FILE.name} lists an ID more than once", duplicated_in_filter=duplicated_in_filter)

    evidence_paths = [GOLD_EVIDENCE["harness_patch"], *GOLD_EVIDENCE["files"]]
    missing_evidence = [f for f in evidence_paths if not (REPO_DIR / f).is_file()]
    if missing_evidence:
        stop("gold evidence files are missing", missing_evidence=missing_evidence)

    eligible = read_ids(ELIGIBLE_FILE)
    if len(eligible) != ELIGIBLE_COUNT:
        stop(f"{ELIGIBLE_FILE.name} has {len(eligible)} IDs, expected {ELIGIBLE_COUNT}", eligible=eligible)

    dev_split_ids = split_ids(SWE_BENCH_LITE, SWE_BENCH_LITE_REVISION, "dev")
    check_eligible_against_dev(eligible, dev_split_ids)

    test_ids = split_ids(SWE_BENCH_LITE, SWE_BENCH_LITE_REVISION, "test")
    duplicated_in_test = sorted(i for i, n in Counter(test_ids).items() if n > 1)
    if duplicated_in_test:
        stop("the test split lists an ID more than once", duplicated_in_test=duplicated_in_test)
    heldout = sorted(set(test_ids) - set(filtered))
    if len(heldout) != HELDOUT_COUNT:
        stop(
            f"held-out set has {len(heldout)} IDs, expected {HELDOUT_COUNT} "
            f"(test split {len(test_ids)}, filter list {len(filtered)})",
            filter_ids_not_in_test=sorted(set(filtered) - set(test_ids)),
        )

    dev, unused = select_dev(eligible, SEED, DEV_COUNT)
    if len(dev) != DEV_COUNT:
        stop(f"the draw selected {len(dev)} IDs, expected {DEV_COUNT}", dev=dev)
    overlap = sorted(set(dev) & set(heldout))
    if overlap:
        stop("dev and held-out overlap", overlap=overlap)

    zsb_ids = split_ids(SWT_BENCH_LITE_ZSB, SWT_BENCH_LITE_ZSB_REVISION, "test")
    cross_check = zsb_cross_check(heldout, zsb_ids)

    eligible_text = ids_text(eligible)
    dev_text = ids_text(dev)
    heldout_text = ids_text(heldout)

    manifest = {
        "version": "v1",
        "datasets": {
            "swe_bench_lite": {
                "name": SWE_BENCH_LITE,
                "revision": SWE_BENCH_LITE_REVISION,
                "dev_split": "dev",
                "heldout_split": "test",
            },
            "swt_bench_lite_zsb": {
                "name": SWT_BENCH_LITE_ZSB,
                "revision": SWT_BENCH_LITE_ZSB_REVISION,
                "split": "test",
            },
        },
        "filter": {
            "file": FILTER_FILE.name,
            "source": FILTER_SOURCE,
            "sha256_raw_bytes": FILTER_SHA256,
        },
        "draw": {
            "seed": SEED,
            "method": METHOD,
        },
        "counts": {
            "eligible": len(eligible),
            "dev": len(dev),
            "unused_dev": len(unused),
            "test_split": len(test_ids),
            "filter_list": len(filtered),
            "heldout": len(heldout),
        },
        "unused_dev": unused,
        "id_files_sha256_normalized": {
            ELIGIBLE_FILE.name: normalized_sha256(eligible_text),
            DEV_FILE.name: normalized_sha256(dev_text),
            HELDOUT_FILE.name: normalized_sha256(heldout_text),
        },
        "gold_evidence": GOLD_EVIDENCE,
        "zsb_cross_check": cross_check,
    }
    manifest_text = json.dumps(manifest, indent=2) + "\n"

    # Mode "xb" fails if the file appeared since the check above, so nothing
    # already on disk is ever overwritten. Bytes, so LF stays LF on Windows.
    for path, text in ((DEV_FILE, dev_text), (HELDOUT_FILE, heldout_text), (MANIFEST_FILE, manifest_text)):
        with open(path, "xb") as f:
            f.write(text.encode("utf-8"))

    print(f"eligible {len(eligible)} | dev {len(dev)} | unused {len(unused)} | heldout {len(heldout)}")
    print(f"unused dev: {unused}")
    print(f"zsb cross-check: {'exact match' if cross_check['match'] else 'MISMATCH'} ({cross_check['zsb_rows']} zsb rows)")

    # The files are written either way, so the mismatch is on record in
    # manifest.json; the run still ends in a failure so it cannot go unnoticed.
    if not cross_check["match"]:
        stop(
            "the held-out set does not match the zsb test split (recorded in manifest.json)",
            only_in_heldout=cross_check["only_in_heldout"],
            only_in_zsb=cross_check["only_in_zsb"],
            duplicated_in_zsb=cross_check["duplicated_in_zsb"],
        )


if __name__ == "__main__":
    main()
