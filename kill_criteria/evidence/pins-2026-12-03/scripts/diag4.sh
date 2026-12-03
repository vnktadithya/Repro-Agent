cd ~/scratch/swt-bench
IMG=exec.eval.x86_64.6f2f77b8f7db4119f42649.9ee9b99900db0e26295e42:latest
T=run_instance_swt_logs/pins-smoke-4/pred_pre__gold/pyvista__pyvista-4315/test_output.txt
echo "== 1. first errors in the test run:"; grep -anE "ImportError|cannot open|Error:|Traceback" "$T" | grep -v pre_state.patch | head -8
echo "== 2. import pyvista inside the image (network off):"
docker run --rm --network none "$IMG" bash -lc 'source /opt/miniconda3/bin/activate && conda activate testbed && cd /testbed && python -c "import pyvista; print(\"import OK\", pyvista.__version__)" 2>&1 | tail -3' </dev/null
echo "== 3. every shared library the vtk modules need but cannot find:"
docker run --rm --network none "$IMG" bash -lc 'source /opt/miniconda3/bin/activate && conda activate testbed && D=$(python -c "import os,vtkmodules; print(os.path.dirname(vtkmodules.__file__))") && for f in "$D"/*.so; do ldd "$f" 2>/dev/null | grep "not found"; done | sort | uniq -c | sort -rn' </dev/null
