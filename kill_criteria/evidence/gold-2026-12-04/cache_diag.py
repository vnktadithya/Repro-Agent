import re, datetime
from pathlib import Path
SUM = re.compile(r"^=+ .*\b(passed|failed|errors?|skipped|no tests ran)\b.* in [0-9.]+ ?s(econds)?", re.M)
root = Path("run_instance_swt_logs")
pids = ["gold_pre", "gold_post", "base_pre", "base_post"]
ids = sorted({p.parent.parent.name for pid in pids for p in (root / pid).glob("*/*/test_output.txt")})
print("instance".ljust(36), "  ".join(p.ljust(22) for p in pids), " (mtime UTC, S=summary line, N=none, n=#directive dirs)")
for i in ids:
    cells = []
    for pid in pids:
        fs = sorted((root / pid / i).glob("*/test_output.txt"))
        if not fs:
            cells.append("MISSING".ljust(22)); continue
        f = fs[-1]
        t = datetime.datetime.fromtimestamp(f.stat().st_mtime, datetime.timezone.utc).strftime("%m-%d %H:%M")
        s = "S" if SUM.search(f.read_text(errors="replace")) else "N"
        cells.append(f"{t} {s} n={len(fs)}".ljust(22))
    print(i.ljust(36), "  ".join(cells))
print(f"instances with cache dirs: {len(ids)}")
