cd ~/scratch/swt-bench
L=run_instance_swt_logs/pins-smoke-1/pred_pre__gold
python3 -c "import json; r=json.load(open('evaluation_results/gold.pins-smoke-1.json')); print('unresolved:', r['unresolved_ids'])"
for id in pydicom__pydicom-901 pydicom__pydicom-1139 pyvista__pyvista-4315; do
  f=$L/$id/test_output.txt
  echo "================ $id  ($(wc -l < "$f") lines)"
  echo "-- test command run:"; grep -anE '^\+ (python -m )?pytest' "$f" | tail -2
  echo "-- error lines:"; grep -anE 'Traceback|Error|error:|Segmentation|Killed|No module named|INTERNALERROR|cannot import|not found' "$f" | grep -v pre_state.patch | head -15
  echo "-- last 25 lines:"; tail -25 "$f"
done
