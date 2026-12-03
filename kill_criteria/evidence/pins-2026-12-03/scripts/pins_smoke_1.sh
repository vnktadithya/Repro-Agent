cd ~/scratch/swt-bench && source .venv/bin/activate
date -Is
python -m src.main --dataset_name princeton-nlp/SWE-bench_Lite --split dev --predictions_path gold --max_workers 1 --run_id pins-smoke-1 --instance_ids \
  pvlib__pvlib-python-1072 pvlib__pvlib-python-1854 \
  pydicom__pydicom-901 pydicom__pydicom-1139 pydicom__pydicom-1256 pydicom__pydicom-1694 \
  sqlfluff__sqlfluff-1517 sqlfluff__sqlfluff-2419 \
  pyvista__pyvista-4315 \
  pylint-dev__astroid-1866 pylint-dev__astroid-1978
echo "exit=$?"; date -Is
docker system df | head -3
