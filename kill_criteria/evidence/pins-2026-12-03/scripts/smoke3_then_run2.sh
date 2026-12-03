cd ~/scratch/swt-bench && source .venv/bin/activate
LOG3=~/scratch/dev23/pins_smoke_3.log
{ date -Is; python -m src.main --dataset_name princeton-nlp/SWE-bench_Lite --split dev --predictions_path gold --max_workers 1 --run_id pins-smoke-3 --instance_ids pyvista__pyvista-4315; echo "exit=$?"; date -Is; } > "$LOG3" 2>&1
tail -6 "$LOG3"
T=run_instance_swt_logs/pins-smoke-3/pred_pre__gold/pyvista__pyvista-4315/test_output.txt
S=$(grep -aE '^=+ .*\b(passed|failed|errors?|skipped|no tests ran)\b.* in [0-9.]+ ?s(econds)?' "$T" 2>/dev/null | tail -1)
echo "pyvista pre-fix summary: ${S:-NO SUMMARY LINE}"
V=$(docker run --rm --network none exec.eval.x86_64.6f2f77b8f7db4119f42649.c978816f8f5cc2db2ecb24:latest bash -lc 'source /opt/miniconda3/bin/activate && conda activate testbed && python -m pip list 2>/dev/null | grep -iE "^vtk " | tr -s " "; ls /usr/lib/x86_64-linux-gnu/libGL.so.1' </dev/null 2>&1 | tr "\n" " ")
echo "image: $V"
HEAD=$(git log -1 --format=%h); DIRTY=$(git status --short src)
echo "harness: $HEAD dirty=[${DIRTY}]"
if [ -n "$S" ] && echo "$V" | grep -q "vtk 9.2.6" && echo "$V" | grep -q "libGL.so.1" && [ "$HEAD" = "0ff02c1" ] && [ -z "$DIRTY" ]; then
  echo "ALL CHECKS PASS -> starting gold-dev23-2"
  { date -Is; python -m src.main --dataset_name princeton-nlp/SWE-bench_Lite --split dev --predictions_path gold --max_workers 1 --run_id gold-dev23-2; echo "exit=$?"; date -Is; } > ~/scratch/dev23/gold-dev23-2.log 2>&1
else
  echo "CHECK FAILED -> run 2 NOT started"
  tail -20 "image_build_logs/instances/exec.eval.x86_64.6f2f77b8f7db4119f42649.c978816f8f5cc2db2ecb24__latest/build_image.log"
fi
