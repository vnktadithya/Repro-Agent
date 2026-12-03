cd ~/scratch/swt-bench && source .venv/bin/activate
LOG=~/scratch/dev23/pins_smoke_6.log
{ date -Is; python -m src.main --dataset_name princeton-nlp/SWE-bench_Lite --split dev --predictions_path gold --max_workers 1 --run_id pins-smoke-6 --instance_ids pyvista__pyvista-4315; echo "exit=$?"; date -Is; } > "$LOG" 2>&1
tail -6 "$LOG"
ERR0=$(grep -c "Instances with errors: 0" "$LOG")
T=run_instance_swt_logs/pins-smoke-6/pred_pre__gold/pyvista__pyvista-4315/test_output.txt
S=$(grep -aE '^=+ .*\b(passed|failed|errors?|skipped|no tests ran)\b.* in [0-9.]+ ?s(econds)?' "$T" 2>/dev/null | tail -1)
echo "errors=0 line: $ERR0 | pyvista pre-fix summary: ${S:-NO SUMMARY LINE}"
IMG=$(grep -aoE 'exec\.eval\.x86_64\.6f2f77b8f7db4119f42649\.[0-9a-f]{22}:latest' run_instance_swt_logs/pins-smoke-6/pred_pre__gold/pyvista__pyvista-4315/run_instance.log | tail -1)
V=$(docker run --rm --network none "$IMG" bash -lc 'source /opt/miniconda3/bin/activate && conda activate testbed && python -m pip list 2>/dev/null | grep -iE "^vtk " | tr -s " "; ls /usr/lib/x86_64-linux-gnu/libGL.so.1 /usr/lib/x86_64-linux-gnu/libXrender.so.1' </dev/null 2>&1 | tr "\n" " ")
echo "image [$IMG]: $V"
HEAD=$(git log -1 --format=%h); DIRTY=$(git status --short src); EXP=$(cat ~/scratch/dev23/expected_head)
echo "harness: $HEAD (expected $EXP) dirty=[${DIRTY}]"
if [ "$ERR0" = "1" ] && [ -n "$S" ] && [ -n "$IMG" ] && echo "$V" | grep -q "vtk 9.2.6" && echo "$V" | grep -q "libGL.so.1" && echo "$V" | grep -q "libXrender.so.1" && ! echo "$V" | grep -q "cannot access" && [ "$HEAD" = "$EXP" ] && [ -z "$DIRTY" ]; then
  echo "ALL CHECKS PASS -> starting gold-dev23-2 at $(date -Is)"
  { date -Is; python -m src.main --dataset_name princeton-nlp/SWE-bench_Lite --split dev --predictions_path gold --max_workers 1 --run_id gold-dev23-2; echo "exit=$?"; date -Is; } > ~/scratch/dev23/gold-dev23-2.log 2>&1
else
  echo "CHECK FAILED -> run 2 NOT started"
  grep -anE "Hash Sum|^E: |E: |https://|test -f|Setting up libgl1|Setting up libxrender" image_build_logs/instances/exec.eval.x86_64.6f2f77b8f7db4119f42649.*__latest/build_image.log | tail -15
fi
