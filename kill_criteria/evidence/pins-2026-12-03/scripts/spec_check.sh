cd ~/scratch/swt-bench
echo "== HEAD and local changes in src/"; git log -1 --format='%h %s'; git status --short src; echo "   (no lines above = clean)"
echo "== spec entries (constants.py)"
awk '(NR>=652&&NR<=656)||(NR>=704&&NR<=716)||(NR>=744&&NR<=749)||(NR>=789&&NR<=826){print NR": "$0}' src/constants.py
echo "== requirements file paths"
grep -n '"sqlfluff/sqlfluff": \["requirements_dev.txt"\]\|"pyvista/pyvista": \["requirements_test.txt"' src/constants.py
echo "== where the spec keys are used (exec_spec.py)"
grep -n 'install\["install"\]\|"eval_commands" in install\|"pip_packages" in install\|"pre_install" in self.install\|install.get("packages"' src/exec_spec.py
