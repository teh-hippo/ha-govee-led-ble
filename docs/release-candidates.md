# Release candidates

Start from an exact published candidate that contains the change.
This guide covers installation and hardware qualification, not publication.

## Installing and qualifying a candidate

1. Confirm the target Home Assistant instance, approved actions and each device's firmware and hardware.
   Record the running version and enough of the device's current state to put it back.
   Include the saved mode and settings when the light is off.
   If you cannot restore the starting state, stop before changing it.
2. Open **Govee LED BLE** in **HACS** (shown as **Marketplace** on some setups), refresh the release list and select
   the exact published tag under **Download** or **Redownload**.
   For automated installation, call `update.install` with that tag as `version`.
   The prerelease preference changes update prompts, not exact-version selection.
3. Restart Home Assistant when authorised.
   After restart, check `integration_version` in the `ha_govee_led_ble/editor/devices` response.
   If you defer restart, report the version downloaded to disk and the version still running separately.
4. Exercise the affected workflows.
   Check a fresh reply from the device where possible, not just the value Home Assistant requested.
   When the device cannot report a setting, record delivery or acknowledgement separately from what you see the
   device do.
5. Restore device state even after a failed check and verify it by available independent observation.
   Report the exact running version, commit, checks, blocked or unverified items, and cleanup result.
   Keep diagnostics private.

For publication and recovery procedures, follow [release publication](release-publication.md).
