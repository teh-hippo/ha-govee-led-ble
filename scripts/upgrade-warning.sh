#!/usr/bin/env bash
set -euo pipefail

tag="${1:?Pass the proposed release tag}"
[[ "$tag" =~ ^v[0-9]+\.[0-9]+\.[0-9]+(-rc\.[0-9]+)?$ ]]

# The temporary profile migration and its warning retire together.
[[ -f custom_components/ha_govee_led_ble/migration/__init__.py ]] || exit 0
echo '## ⚠️ Breaking change: back up Home Assistant before upgrading'
echo
echo '**Take a full Home Assistant backup and record important effects before installing this update.**'
echo 'Requires Home Assistant 2026.11 or newer.'
echo 'Keep existing config entries. Saved effects migrate on a best-effort basis; some may need recreating.'
echo 'Check automations for removed H6099, DreamView and H1AB2 actions.'
echo "Read the [upgrade guide](https://github.com/${GITHUB_REPOSITORY:-teh-hippo/ha-govee-led-ble}/blob/$tag/docs/compatibility.md#open-upgrade-gaps)."
echo
