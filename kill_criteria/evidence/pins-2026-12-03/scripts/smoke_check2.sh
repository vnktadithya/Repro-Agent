cd ~/scratch/swt-bench
RUN=pins-smoke-2; L=run_instance_swt_logs/$RUN
tail -12 ~/scratch/dev23/pins_smoke_2.log
echo "== pre-fix suite ran?"
for d in $L/pred_pre__gold/*/; do
  id=$(basename "$d")
  s=$(grep -aE '^=+ .*\b(passed|failed|errors?|skipped|no tests ran)\b.* in [0-9.]+ ?s(econds)?' "$d/test_output.txt" 2>/dev/null | tail -1)
  printf '%-30s %s\n' "$id" "${s:-NO SUMMARY LINE}"
done
echo "== versions in image"
grep -E 'pydicom-(901|1139)|pyvista-4315' ~/kc_capture/hashes_pinned_v2.txt | while read -r id ver e1 e2 es i1 i2 is; do
  printf '%-30s ' "$id"
  docker run --rm --network none "exec.eval.x86_64.${e2}.${i2}:latest" bash -lc 'source /opt/miniconda3/bin/activate && conda activate testbed && python -m pip list 2>/dev/null | grep -iE "^(pytest|vtk) " | tr -s " " | tr "\n" ";"; ls /usr/lib/x86_64-linux-gnu/libGL.so.1 2>/dev/null || true' </dev/null 2>&1 | tail -1
done
