import json, re, sys
from pathlib import Path
run_id = sys.argv[1]
rep = json.loads(Path(f"evaluation_results/gold.{run_id}.json").read_text())
ids = sorted(set(rep["resolved_ids"]) | set(rep["unresolved_ids"]) | set(rep["error_ids"]))
SUM = re.compile(r"^=+ .*\b(passed|failed|errors?|skipped|no tests ran)\b.* in [0-9.]+ ?s(econds)?", re.M)
def summary(side, i):
    f = Path(f"run_instance_swt_logs/{run_id}/pred_{side}__gold/{i}/test_output.txt")
    if not f.exists():
        return None, "MISSING-FILE"
    m = list(SUM.finditer(f.read_text(errors="replace")))
    return (True, m[-1].group(0).strip("= ")) if m else (None, "NO-SUMMARY")
print(f"report: total={rep['total_instances']} resolved={rep['resolved_instances']} "
      f"unresolved={rep['unresolved_instances']} error={rep['error_instances']} ids_in_report={len(ids)}")
ran = 0
for i in ids:
    status = "resolved" if i in rep["resolved_ids"] else "unresolved" if i in rep["unresolved_ids"] else "error"
    ok, pre = summary("pre", i)
    _, post = summary("post", i)
    ran += bool(ok)
    print(f"{'OK ' if ok else 'BAD'} {i:40s} {status:10s} pre: {pre} | post: {post}")
print(f"suite ran at pre-fix: {ran}/{len(ids)}")
