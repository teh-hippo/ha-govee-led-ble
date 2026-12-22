#!/usr/bin/env bash
set -euo pipefail
caller_pwd="$PWD"
cd "$(dirname "$0")/.."

mode="${1:-runtime}"
kaitai="custom_components/ha_govee_led_ble"
compiler_version="$(<.kaitai-version)"
# Every schema is a root and every root is a runtime module, so a model adds only its own .ksy.
mapfile -d '' -t block_specs < <(find "$kaitai/protocol/blocks" -maxdepth 1 -type f -name '*.ksy' -printf 'protocol/blocks/%f\0' | LC_ALL=C sort -z)
mapfile -d '' -t model_specs < <(find "$kaitai/models" -mindepth 2 -maxdepth 2 -type f -name '*.ksy' -printf 'models/%P\0' | LC_ALL=C sort -z)
specs=("${block_specs[@]}" "${model_specs[@]}")
mapfile -t block_modules < <(for spec in "${block_specs[@]}"; do basename "$spec" .ksy; done | sed 's/$/.py/' | LC_ALL=C sort)
mapfile -t model_expected < <(for spec in "${model_specs[@]}"; do basename "$spec" .ksy; done | sed 's/$/.py/' | LC_ALL=C sort)
mapfile -t expected < <(printf '%s\n' __init__.py "${block_modules[@]}" "${model_expected[@]}" | LC_ALL=C sort)

compiler=()
resolve_compiler() {
  if [[ -n "${KAITAI_STRUCT_COMPILER:-}" ]]; then
    compiler=("$KAITAI_STRUCT_COMPILER")
  elif command -v kaitai-struct-compiler >/dev/null 2>&1; then
    compiler=(kaitai-struct-compiler)
  else
    echo "kaitai-struct-compiler $compiler_version is required; install the official Debian package or set KAITAI_STRUCT_COMPILER" >&2
    exit 1
  fi

  version="$("${compiler[@]}" --version 2>&1)"
  if [[ "$version" != "kaitai-struct-compiler $compiler_version" ]]; then
    echo "kaitai-struct-compiler $compiler_version is required; found: $version" >&2
    exit 1
  fi
}

if [[ "$mode" == verify ]]; then
  resolve_compiler
  printf '%s\n' "kaitai-struct-compiler $compiler_version"
  exit 0
fi

package_args=(
  --python-package
  custom_components.ha_govee_led_ble.protocol.generated
)

resolve_caller_path() {
  if [[ "$1" == /* ]]; then
    realpath -m -- "$1"
  else
    realpath -m -- "$caller_pwd/$1"
  fi
}

case "$mode" in
  runtime)
    output="${2:+$(resolve_caller_path "$2")}"
    output="${output:-$PWD/custom_components/ha_govee_led_ble/protocol/generated}"
    install_targets=("${block_modules[@]}" __init__.py "${model_expected[@]}")
    prune_keep=("${expected[@]}")
    ;;
  model)
    if [[ -z "${2:-}" ]]; then
      echo "model generation requires an existing model .ksy path" >&2
      exit 2
    fi
    resolved_spec="$(resolve_caller_path "$2")"
    if [[ ! -f "$resolved_spec" || "$resolved_spec" != "$PWD/$kaitai/"* ]]; then
      echo "model generation requires an existing .ksy path under $kaitai: $2" >&2
      exit 2
    fi
    model_spec="${resolved_spec#"$PWD/$kaitai/"}"
    is_model=false
    for spec in "${model_specs[@]}"; do
      [[ "$spec" == "$model_spec" ]] && is_model=true
    done
    if [[ "$is_model" != true ]]; then
      echo "model generation accepts only models/<sku>/<sku>.ksy schemas: $2" >&2
      exit 2
    fi
    model_module="$(basename "$model_spec" .ksy).py"
    duplicate_count=0
    for spec in "${specs[@]}"; do
      [[ "$(basename "$spec" .ksy).py" == "$model_module" ]] && ((duplicate_count += 1))
    done
    if ((duplicate_count != 1)); then
      echo "duplicate schema module name for $2: $model_module" >&2
      exit 1
    fi
    specs=("$model_spec")
    output="${3:+$(resolve_caller_path "$3")}"
    output="${output:-$PWD/custom_components/ha_govee_led_ble/protocol/generated}"
    install_targets=("$model_module")
    prune_keep=("${expected[@]}")
    ;;
  tests)
    # Test-only lamps: compiled against the runtime blocks, never shipped.
    mapfile -d '' -t specs < <(find tests/lamps -maxdepth 1 -type f -name '*.ksy' -printf '%P\0' | LC_ALL=C sort -z)
    mapfile -t expected < <(for spec in "${specs[@]}"; do basename "$spec" .ksy; done | sed 's/$/.py/' | LC_ALL=C sort)
    kaitai_inputs="tests/lamps"
    output="tests/lamps/generated"
    install_targets=("${expected[@]}")
    prune_keep=("${expected[@]}")
    ;;
  *)
    echo "usage: $0 [runtime|model <spec>|tests|verify] [output-directory]" >&2
    exit 2
    ;;
esac

stage="$PWD/.build/kaitai-stage-${BASHPID}"
trap 'rm -rf "$stage"' EXIT
rm -rf "$stage"
mkdir -p "$stage" "$output"

resolve_compiler

inputs=()
parse_only=()
for spec in "${specs[@]}"; do
  [[ "$spec" == *.ksy ]] || spec="$spec.ksy"
  path="${kaitai_inputs:-$kaitai}/$spec"
  # Shared writers build most messages, so a model's own types only read unless its schema says otherwise.
  if [[ "$spec" == models/* ]] && ! grep -q '^  -builds-messages: true$' "$path"; then
    parse_only+=("$path")
  else
    inputs+=("$path")
  fi
done

compile() {
  "${compiler[@]}" --target python "$1" --import-path "$kaitai" --outdir "$2" "${package_args[@]}" "${@:3}"
}

# Each run also compiles what it imports, so the full version of a shared block must land last.
if ((${#parse_only[@]})); then
  compile --no-auto-read "$stage" "${parse_only[@]}"
fi
if ((${#inputs[@]})); then
  compile --read-write "$stage" "${inputs[@]}"
fi

# Peer-schema imports come from an unordered compiler collection.
python3 - "$stage" <<'PY'
import ast
import sys
from pathlib import Path

paths = list(Path(sys.argv[1]).glob("*.py"))
modules = {path.stem for path in paths}
for path in paths:
    source = path.read_text(encoding="utf-8")
    lines = source.splitlines(keepends=True)
    imports = [
        node
        for node in ast.parse(source).body
        if isinstance(node, ast.Import | ast.ImportFrom)
        and all(alias.name in modules for alias in node.names)
    ]
    blocks = sorted("".join(lines[node.lineno - 1 : node.end_lineno]) for node in imports)
    for node, block in reversed(list(zip(imports, blocks, strict=True))):
        lines[node.lineno - 1 : node.end_lineno] = block.splitlines(keepends=True)
    path.write_text("".join(lines), encoding="utf-8")
PY

if [[ "$mode" != tests ]] && ((${#inputs[@]})); then
  uv run --no-sync python scripts/schema_writers.py "$stage" "${inputs[@]}"
fi

if [[ "$mode" == runtime ]]; then
  : >"$stage/__init__.py"
  mapfile -t actual < <(find "$stage" -maxdepth 1 -type f -name '*.py' -printf '%f\n' | LC_ALL=C sort)
  if ! diff -u <(printf '%s\n' "${expected[@]}") <(printf '%s\n' "${actual[@]}"); then
    echo "runtime protocol output set differs from the .ksy schemas; check duplicate file or meta.id names" >&2
    exit 1
  fi
fi

python3 - "$stage" "$output" "${#install_targets[@]}" "${install_targets[@]}" "${prune_keep[@]}" <<'PY'
import os
import shutil
import sys
from pathlib import Path

stage = Path(sys.argv[1])
output = Path(sys.argv[2])
target_count = int(sys.argv[3])
install_targets = sys.argv[4 : 4 + target_count]
keep = set(sys.argv[4 + target_count :])

for existing in output.glob("*.py"):
    if existing.name not in keep:
        existing.unlink(missing_ok=True)

for filename in install_targets:
    generated = stage / filename
    if not generated.is_file():
        raise SystemExit(f"expected Kaitai output {filename} was not generated; check meta.id")
    temporary = output / f".{filename}.new-{os.getpid()}"
    try:
        with temporary.open("wb") as destination, generated.open("rb") as source:
            shutil.copyfileobj(source, destination)
        temporary.chmod(0o644)
        os.replace(temporary, output / filename)
    finally:
        temporary.unlink(missing_ok=True)
PY
