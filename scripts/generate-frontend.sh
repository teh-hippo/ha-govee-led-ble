#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

output="${1:-custom_components/ha_govee_led_ble/frontend}"
expected_node="$(cat .node-version)"
actual_node="$(node --version)"
if [[ "$actual_node" != "v$expected_node" ]]; then
  echo "Node.js $expected_node is required; found $actual_node" >&2
  exit 1
fi

stage="$PWD/.build/frontend-stage-${BASHPID}"
trap 'rm -rf "$stage"' EXIT
rm -rf "$stage"
mkdir -p "$stage" "$output"

FRONTEND_OUT_DIR="$stage" npm --prefix frontend run build

mapfile -t generated < <(
  find "$stage" -mindepth 1 -printf '%P\n' | LC_ALL=C sort
)
if ! diff -u <(printf '%s\n' "effect-studio-bootstrap.js") <(printf '%s\n' "${generated[@]}"); then
  echo "frontend build must generate exactly effect-studio-bootstrap.js" >&2
  exit 1
fi

for filename in "$output"/effect-studio-*-*.js "$output/manifest.json"; do
  [[ -f "$filename" ]] && rm -f "$filename"
done

temporary="$output/.effect-studio-bootstrap.js.new-${BASHPID}"
install -m 0644 "$stage/effect-studio-bootstrap.js" "$temporary"
mv -f "$temporary" "$output/effect-studio-bootstrap.js"
