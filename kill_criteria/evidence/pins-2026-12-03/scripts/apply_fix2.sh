set -e
R=/mnt/c/Users/vnkta/Downloads/Github_Repos/Repro_Agent
cd ~/scratch/swt-bench && source .venv/bin/activate
echo "== 901 cause:"; grep -a -m2 "unrecognized arguments" run_instance_swt_logs/pins-smoke-1/pred_pre__gold/pydicom__pydicom-901/test_output.txt || echo "   NOT the --no-header error"
echo "== harness test command:"; grep -n '^TEST_PYTEST = ' src/constants.py
python3 ~/scratch/dev23/fix2.py ~/scratch/swt-bench "$R/kill_criteria/pins/dev23_pins.json"
python3 -m json.tool "$R/kill_criteria/pins/dev23_pins.json" > /dev/null && echo "json ok"
cp "$R/kill_criteria/pins/dev23_pins.json" src/env_pins.json && cmp src/env_pins.json "$R/kill_criteria/pins/dev23_pins.json" && echo "copies identical"
python -c "import src.constants as c; m=c.MAP_VERSION_TO_INSTALL; print(m['pydicom/pydicom']['1.3']); print(m['pyvista/pyvista']['0.39'])"
git add src/constants.py src/env_pins.json
git commit -q -m "dev23 pins v2: pytest 6.0.0 for pydicom 1.3/2.0 (--no-header), libgl1 pre_install for pyvista, unknown-key guard"
git log -2 --format='%h %s'
git format-patch -2 --stdout > "$R/kill_criteria/pins/swt-bench_be12d4c_dev23-pins.patch"
git diff --stat be12d4c
