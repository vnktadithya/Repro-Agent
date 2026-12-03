echo "== 1. PyPI caps"; python3 ~/scratch/dev23/pin_lookup.py
echo "== 2. astroid build-system at base commits"
D=~/scratch/repos/pylint-dev__astroid
for p in 1268:ce5cbce5ba 1333:d2a5b3c7b1 1196:39c2a98059 1866:6cf238d089 1978:0c9ab0fe56; do
  id=${p%%:*}; b=${p##*:}
  echo "-- astroid-$id @ $b  setup.py: $(git -C "$D" cat-file -e "$b:setup.py" 2>/dev/null </dev/null && echo yes || echo no)"
  git -C "$D" show "$b:pyproject.toml" </dev/null 2>/dev/null | sed -n '/^\[build-system\]/,/^\[project\]/p' | grep -v '^\[project\]'
done
echo "== 3. yanked stub inside a py3.9 env image (pyvista 83cf27a8), env's own pip"
docker run --rm exec.env.x86_64.83cf27a89a99631c4975fc:latest bash -lc '
  source /opt/miniconda3/bin/activate && conda activate testbed
  python -m pip --version
  cd /tmp && echo types-pkg_resources > req.txt && echo "types-pkg_resources==0.1.3" > c.txt
  echo "-- plain:";        python -m pip download --no-deps -d a -r req.txt 2>&1 | tail -1
  echo "-- exact pin via constraints:"; python -m pip download --no-deps -d b -r req.txt -c c.txt 2>&1 | tail -1
'
