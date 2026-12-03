cd ~/scratch/swt-bench && source .venv/bin/activate
IMG=exec.eval.x86_64.6f2f77b8f7db4119f42649.f4b10b34dd07c7604f76d7:latest
V=$(docker run --rm --network none "$IMG" bash -lc 'source /opt/miniconda3/bin/activate && conda activate testbed && python -m pip list 2>/dev/null | grep -iE "^vtk " | tr -s " "; ls /usr/lib/x86_64-linux-gnu/libGL.so.1 /usr/lib/x86_64-linux-gnu/libXrender.so.1' </dev/null 2>&1 | tr "\n" " ")
HEAD=$(git log -1 --format=%h); DIRTY=$(git status --short src)
echo "image: $V"; echo "harness: $HEAD dirty=[${DIRTY}]"
if echo "$V" | grep -q "vtk 9.2.6" && echo "$V" | grep -q "libXrender.so.1" && ! echo "$V" | grep -q "cannot access" && [ "$HEAD" = "42cea99" ] && [ -z "$DIRTY" ]; then
  echo "ALL CHECKS PASS -> starting gold-dev23-2 at $(date -Is)"
  { date -Is; python -m src.main --dataset_name princeton-nlp/SWE-bench_Lite --split dev --predictions_path gold --max_workers 1 --run_id gold-dev23-2; echo "exit=$?"; date -Is; } > ~/scratch/dev23/gold-dev23-2.log 2>&1
else
  echo "CHECK FAILED -> run 2 NOT started"
fi
