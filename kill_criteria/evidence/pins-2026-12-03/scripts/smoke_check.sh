cd ~/scratch/swt-bench
RUN=pins-smoke-1
L=run_instance_swt_logs/$RUN
echo "== report"; python3 -c "import json; r=json.load(open('evaluation_results/gold.$RUN.json')); [print(f'  {k}: {len(v) if isinstance(v,list) else v}') for k,v in r.items() if not isinstance(v,dict)]"
echo "== pre-fix suite ran? (last pytest summary line in pred_pre__gold)"
for d in $L/pred_pre__gold/*/; do
  id=$(basename "$d")
  s=$(grep -aE '^=+ .*\b(passed|failed|errors?|skipped|no tests ran)\b.* in [0-9.]+ ?s(econds)?' "$d/test_output.txt" 2>/dev/null | tail -1)
  printf '%-30s %s\n' "$id" "${s:-NO SUMMARY LINE}"
done
echo "== package versions inside each built instance image (network off)"
grep -E 'pvlib-python-(1072|1854)|pydicom-(901|1139|1256|1694)|sqlfluff-(1517|2419)|pyvista-4315|astroid-(1866|1978)' ~/kc_capture/hashes_pinned.txt | while read -r id ver e1 e2 es i1 i2 is; do
  img="exec.eval.x86_64.${e2}.${i2}:latest"
  printf '%-30s ' "$id"
  docker run --rm --network none "$img" bash -lc 'source /opt/miniconda3/bin/activate && conda activate testbed && python -m pip list 2>/dev/null | grep -iE "^(numpy|pytest|vtk|setuptools|types.pkg.resources) " | tr -s " " | tr "\n" ";"; [ -f /etc/pip.conf ] && echo " pip.conf=yes" || echo " pip.conf=no"' </dev/null 2>&1 | tail -1
done
