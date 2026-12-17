#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

models_dir="${MODELS_DIR:-custom_components/ha_govee_led_ble/models}"
output="${GITHUB_OUTPUT:-/dev/null}"

shopt -s nullglob
catalogues=("$models_dir"/*/scenes.json)
((${#catalogues[@]})) || { echo "no committed scenes.json under $models_dir" >&2; exit 1; }

failed=()
for path in "${catalogues[@]}"; do
  sku="$(basename "$(dirname "$path")")"
  sku="${sku^^}"
  uv run --no-sync python -m tools.scene_catalogue --sku "$sku" || failed+=("$sku")
done

if ((${#failed[@]})); then
  echo "failed=${failed[*]}" >> "$output"
  echo "No catalogue change will be proposed; failed: ${failed[*]}" >&2
  exit 1
fi
if [[ -n "$(git status --porcelain -- "$models_dir")" ]]; then
  echo "changed=true" >> "$output"
fi
