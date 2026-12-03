cd ~/scratch/swt-bench
F=image_build_logs/base/exec.env.x86_64.88a97955fac39a1527c186__latest/setup_env.sh
echo "== env 88a97955: python and numpy lines in setup_env.sh"
grep -n -E "python=|numpy" "$F"
D=~/scratch/repos/pvlib__pvlib-python
for pair in 1072:04a523fafb 1154:0b8f24c265 1606:c78b50f433 1707:40e9e978c1 1854:27a3a07ebc; do
  id=${pair%%:*}; b=${pair##*:}
  echo "== pvlib-$id @ $b"
  for f in setup.py pyproject.toml; do
    git -C "$D" show "$b:$f" </dev/null 2>/dev/null | grep -n -i -E "numpy|python_requires|requires-python" | sed "s|^|   $f:|"
  done
done
