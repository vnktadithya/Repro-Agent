echo "== PyPI"
for v in 1.19.2 1.19.3; do
  curl -s --max-time 30 https://pypi.org/pypi/numpy/$v/json | python3 -c "import json,sys; j=json.load(sys.stdin); fs=j['urls']; print('$v', 'first upload', min(f['upload_time_iso_8601'] for f in fs), '| cp39 wheels:', sum('cp39' in f['filename'] for f in fs))"
done
echo "== conda, inside exec.env.x86_64.88a97955fac39a1527c186"
docker run --rm exec.env.x86_64.88a97955fac39a1527c186:latest bash -lc '
  source /opt/miniconda3/bin/activate
  echo "-- channels"; conda config --show channels
  echo "-- installed in testbed"; conda list -n testbed "^(python|numpy|pandas|scipy)$"
  echo "-- numpy 1.19.x builds available"; conda search "numpy>=1.19,<1.20" 2>&1 | grep -E "Name|py39" || echo "   none for py39"
'
