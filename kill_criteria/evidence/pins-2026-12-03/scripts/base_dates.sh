R=run_instance_swt_logs/gold-dev23-1/pred_pre__gold
MAP=${MAP:-$HOME/kc_capture/env_map.txt}
REPOS=${REPOS:-$HOME/scratch/repos}
mkdir -p "$REPOS"
for d in "$R"/*/; do
  id=$(basename "$d")
  read -r repo ver base < <(python3 -c 'import json,sys; j=json.load(open(sys.argv[1])); print(j["repo"], j["version"], j["base_commit"])' "$d/exec_spec.json")
  dir="$REPOS/${repo//\//__}"
  [ -d "$dir" ] || git clone -q --filter=tree:0 --no-checkout "https://github.com/$repo" "$dir" </dev/null
  env=$(awk -v i="$id" '$1==i { print ($3!="-") ? $3 : $4 }' "$MAP")
  cdate=$(git -C "$dir" log -1 --format=%cI "$base" 2>/dev/null || echo MISSING)
  adate=$(git -C "$dir" log -1 --format=%aI "$base" 2>/dev/null || echo MISSING)
  printf '%-8s %-36s %-5s %-10s %-25s %s\n' "${env:0:8}" "$id" "$ver" "${base:0:10}" "$cdate" "$adate"
done </dev/null | sort -k1,1 -k5,5
