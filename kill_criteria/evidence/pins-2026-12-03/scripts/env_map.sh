#!/usr/bin/env bash
R=run_instance_swt_logs/gold-dev23-1/pred_pre__gold
REP=evaluation_results/gold.gold-dev23-1.json
printf '%-36s %-5s %-22s %-22s %-22s %s\n' ID VER ENV_prepare ENV_runlog INST_hash UNREMOVED
for d in "$R"/*/; do
  id=$(basename "$d")
  ver=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["version"])' "$d/exec_spec.json")
  pl=$(grep -lE "found for ${id}( |$)" image_build_logs/instances/*/prepare_image.log 2>/dev/null | head -1)
  envp=$(grep -hoE "exec\.env\.x86_64\.[0-9a-f]{22}:latest (not )?found for ${id}( |$)" $pl 2>/dev/null | grep -oE '[0-9a-f]{22}' | head -1)
  envr=$(grep -hoE 'exec\.env\.x86_64\.[0-9a-f]{22}' "$d/run_instance.log" 2>/dev/null | grep -oE '[0-9a-f]{22}' | sort -u | paste -sd,)
  inst=$(basename "$(dirname "$pl")" 2>/dev/null | grep -oE '\.[0-9a-f]{22}__latest$' | grep -oE '[0-9a-f]{22}')
  un=$( [ -n "$inst" ] && grep -q "$inst" "$REP" && echo yes || echo no)
  printf '%-36s %-5s %-22s %-22s %-22s %s\n' "$id" "$ver" "${envp:--}" "${envr:--}" "${inst:--}" "$un"
done < /dev/null | sort -k3,3 -k1,1
