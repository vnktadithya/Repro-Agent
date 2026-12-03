cd ~/scratch/swt-bench
B=image_build_logs/instances/exec.eval.x86_64.6f2f77b8f7db4119f42649.c978816f8f5cc2db2ecb24__latest
IMG=exec.eval.x86_64.6f2f77b8f7db4119f42649.c978816f8f5cc2db2ecb24:latest
T=run_instance_swt_logs/pins-smoke-3/pred_pre__gold/pyvista__pyvista-4315/test_output.txt
echo "== 1. apt line in setup_repo.sh:"; grep -n "apt\|libgl" "$B/setup_repo.sh"
echo "== 2. apt result in build log:"; grep -anE "Setting up libgl|libgl1|Hash Sum|^E: |E: " "$B/build_image.log" | head -12
echo "== 3. inside the image (network off):"
docker run --rm --network none "$IMG" bash -lc 'dpkg -l | grep -E "libgl1|libglvnd0|libglx0" | cut -c1-60; echo "-- ldconfig:"; ldconfig -p | grep -i "libGL\.so"; echo "-- find:"; find / -xdev -name "libGL.so*" 2>/dev/null | head -5' </dev/null 2>&1
echo "== 4. test output errors:"; grep -anE "Error|libGL|cannot open|Traceback" "$T" | grep -v pre_state.patch | head -12
echo "== 5. test output, last 15 lines before the git checkout:"; grep -an "^+ git checkout" "$T" | tail -1; awk '/^\+ git checkout/{exit} {buf[NR%15]=$0} END{for(i=NR+1;i<=NR+15;i++) if(buf[i%15]!="") print buf[i%15]}' "$T"
