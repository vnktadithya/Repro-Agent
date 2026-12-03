cd ~/scratch/swt-bench
grep -q '^exit=' ~/scratch/dev23/pins_smoke_2.log || { echo "NOT FINISHED YET - wait for exit="; exit 1; }
bash ~/scratch/dev23/smoke_check2.sh
L=run_instance_swt_logs/pins-smoke-2/pred_pre__gold
grep -E 'pydicom-1139|pyvista-4315' ~/kc_capture/hashes_pinned_v2.txt | while read -r id ver e1 e2 es i1 i2 is; do
  grep -qaE '^=+ .* in [0-9.]+ ?s' "$L/$id/test_output.txt" 2>/dev/null && continue
  echo "================ $id"
  echo "-- run_instance.log tail:"; tail -15 "$L/$id/run_instance.log" 2>/dev/null || echo "   (no run log)"
  B=image_build_logs/instances/exec.eval.x86_64.${e2}.${i2}__latest
  echo "-- instance build log tail ($B):"; tail -20 "$B/build_image.log" 2>/dev/null || echo "   (no instance build log)"
  E=image_build_logs/base/exec.env.x86_64.${e2}__latest
  [ -f "$E/build_image.log" ] && { echo "-- env build log tail:"; tail -8 "$E/build_image.log"; }
done
