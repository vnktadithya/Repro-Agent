# DESIGN §8 gold validation from the run-scoped outputs only (pred_pre__gold / pred_post__gold).
# Does not read gold_pre/gold_post/base_pre/base_post (shared cache, not keyed by run or env).
import json, sys, time
from pathlib import Path
sys.path[:0] = [str(Path.cwd()), str(Path.cwd() / "src")]   # run from ~/scratch/swt-bench: same import roots as `python -m src.main`
from src.grading import get_logs_eval

REV = "6ec7bb89b9342f664a54a6e0a6ea6501d3437cc2"   # DESIGN §8 revision of princeton-nlp/SWE-bench_Lite
PASS, FAILS = "PASSED", ("FAILED", "ERROR")

def load_instances():
    from datasets import load_dataset
    for attempt in range(1, 6):
        try:
            ds = load_dataset("princeton-nlp/SWE-bench_Lite", split="dev", revision=REV)
            break
        except Exception as e:
            print(f"load attempt {attempt} failed: {e}", file=sys.stderr); time.sleep(5 * attempt)
    else:
        sys.exit("DATASET LOAD FAILED")
    as_list = lambda v: json.loads(v) if isinstance(v, str) else list(v)
    return {r["instance_id"]: {"repo": r["repo"], "F2P": as_list(r["FAIL_TO_PASS"]), "P2P": as_list(r["PASS_TO_PASS"])} for r in ds}

def statuses(run_id, side, iid, repo):
    f = Path(f"run_instance_swt_logs/{run_id}/pred_{side}__gold/{iid}/test_output.txt")
    m, applied = get_logs_eval(str(f), repo, "unit_test")
    return m, applied

def check(run_id, iid, inst):
    pre, ap_pre = statuses(run_id, "pre", iid, inst["repo"])
    post, ap_post = statuses(run_id, "post", iid, inst["repo"])
    probs = []
    if not (ap_pre and ap_post):
        probs.append(f"patch-applied pre={ap_pre} post={ap_post}")
    for t in inst["F2P"]:
        a, b = pre.get(t, "MISSING"), post.get(t, "MISSING")
        if a not in FAILS or b != PASS:
            probs.append(f"F2P {t}: pre={a} post={b}")
    for t in inst["P2P"]:
        a, b = pre.get(t, "MISSING"), post.get(t, "MISSING")
        if a != PASS or b != PASS:
            probs.append(f"P2P {t}: pre={a} post={b}")
    listed = {t: (pre.get(t, "MISSING"), post.get(t, "MISSING")) for t in inst["F2P"] + inst["P2P"]}
    return probs, listed, (pre, post)

def main(runs, instances, ids):
    print(f"runs={runs} dataset=princeton-nlp/SWE-bench_Lite@{REV[:8]} instances={len(ids)}")
    n_valid = n_agree = 0
    for iid in ids:
        inst = instances[iid]
        res = [check(r, iid, inst) for r in runs]
        valid = [not p for p, _, _ in res]
        agree_lists = all(res[0][1] == r[1] for r in res[1:])
        full_diff = sum(1 for r in res[1:] for k in (0, 1)
                        for t in set(res[0][2][k]) | set(r[2][k]) if res[0][2][k].get(t) != r[2][k].get(t))
        ok = all(valid) and agree_lists
        n_valid += all(valid); n_agree += agree_lists
        print(f"{'OK ' if ok else 'BAD'} {iid:38s} F2P={len(inst['F2P']):<3d} P2P={len(inst['P2P']):<4d} "
              f"valid={'/'.join('Y' if v else 'N' for v in valid)} agree={'Y' if agree_lists else 'N'} other-test-diffs={full_diff}")
        for r, (p, _, _) in zip(runs, res):
            for line in p[:5]:
                print(f"      {r}: {line}")
            if len(p) > 5:
                print(f"      {r}: ... {len(p) - 5} more")
    print(f"gold-valid in every run: {n_valid}/{len(ids)} | listed-test statuses agree across runs: {n_agree}/{len(ids)}")

if __name__ == "__main__":
    runs = sys.argv[1:] or ["gold-dev23-2", "gold-dev23-3"]
    instances = load_instances()
    rep = json.loads(Path(f"evaluation_results/gold.{runs[0]}.json").read_text())
    ids = sorted(rep["resolved_ids"] + rep["unresolved_ids"] + rep["error_ids"])
    missing = [i for i in ids if i not in instances]
    if missing:
        sys.exit(f"ids not in dataset: {missing}")
    main(runs, instances, ids)
