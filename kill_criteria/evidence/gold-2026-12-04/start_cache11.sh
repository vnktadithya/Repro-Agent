cd ~/scratch/swt-bench && source .venv/bin/activate
RUN=gold-dev23-cache11
ARC=~/scratch/dev23/stale_caches_run1
IDS="pvlib__pvlib-python-1072 pvlib__pvlib-python-1154 pvlib__pvlib-python-1606 pvlib__pvlib-python-1707 pvlib__pvlib-python-1854 pydicom__pydicom-1139 pydicom__pydicom-1256 pydicom__pydicom-1413 pydicom__pydicom-1694 pydicom__pydicom-901 pyvista__pyvista-4315"
PIDS="gold_pre gold_post base_pre base_post"
IMG=exec.eval.x86_64.6f2f77b8f7db4119f42649.f4b10b34dd07c7604f76d7:latest
V=$(docker run --rm --network none "$IMG" bash -lc 'source /opt/miniconda3/bin/activate && conda activate testbed && python -m pip list 2>/dev/null | grep -iE "^vtk " | tr -s " "; ls /usr/lib/x86_64-linux-gnu/libGL.so.1 /usr/lib/x86_64-linux-gnu/libXrender.so.1' </dev/null 2>&1 | tr "\n" " ")
HEAD=$(git log -1 --format=%h); DIRTY=$(git status --short src)
PIN=$(python -c "import src.constants as c; print(c.MAP_VERSION_TO_INSTALL['pvlib/pvlib-python']['0.7'].get('pip_constraints'))" 2>&1 | tail -1)
STALE=$(ls -d run_instance_swt_logs/$RUN evaluation_results/gold.$RUN.json "$ARC" 2>/dev/null)
NSRC=0; for p in $PIDS; do for i in $IDS; do [ -d "run_instance_swt_logs/$p/$i" ] && NSRC=$((NSRC+1)); done; done
echo "image: $V"; echo "harness: $HEAD dirty=[${DIRTY}]"; echo "pin-load: $PIN"; echo "stale outputs/archive: [${STALE}]"; echo "cache dirs to archive: $NSRC/44"
if ! { echo "$V" | grep -q "vtk 9.2.6" && echo "$V" | grep -q "libXrender.so.1" && ! echo "$V" | grep -q "cannot access" && [ "$HEAD" = "42cea99" ] && [ -z "$DIRTY" ] && [ "$PIN" = "['numpy==1.19.2']" ] && [ -z "$STALE" ] && [ "$NSRC" = "44" ]; }; then
  echo "CHECK FAILED -> nothing archived, nothing started"; exit 1
fi
for p in $PIDS; do mkdir -p "$ARC/$p"; for i in $IDS; do mv "run_instance_swt_logs/$p/$i" "$ARC/$p/"; done; done
NARC=0; NLEFT=0
for p in $PIDS; do for i in $IDS; do [ -d "$ARC/$p/$i" ] && NARC=$((NARC+1)); [ -e "run_instance_swt_logs/$p/$i" ] && NLEFT=$((NLEFT+1)); done; done
echo "archived: $NARC/44 | left in cache: $NLEFT"
if [ "$NARC" != "44" ] || [ "$NLEFT" != "0" ]; then
  echo "ARCHIVE FAILED -> run NOT started"; exit 1
fi
echo "ALL CHECKS PASS -> starting $RUN at $(date -Is)"
{ date -Is; python -m src.main --dataset_name princeton-nlp/SWE-bench_Lite --split dev --predictions_path gold --max_workers 1 --run_id $RUN --instance_ids $IDS; echo "exit=$?"; date -Is; } > ~/scratch/dev23/$RUN.log 2>&1
