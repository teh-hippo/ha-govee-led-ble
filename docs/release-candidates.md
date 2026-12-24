# Release candidates

Start from an exact published candidate that contains the change.
This guide covers installation and hardware qualification, not publication.

## Release holds

**#973: mode replies and recovery.** Hold candidates containing this change until
[independent review](evidence.md#independent-review) and [regression comparisons](evidence.md#check-for-regressions)
cover every affected identity and shared path, including added and removed static confirmation, music recognition,
signed colour handling and restoration.  Require evidence for any exclusion and resolve unexplained differences.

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

## Checking Effect Studio

Use the same procedure on mounted development source and on an installed candidate.
Record which build you tested.  Detach development source before checking an installed package.

1. On an isolated instance, match the device and its Bluetooth route.  Keep one instance in control at a time.
   For a setup test, remove only a disposable development entry.  Add it again, wait for the first refresh,
   restart and check that one entry loads and Studio opens.
2. With Live off, inventory the offered editors.  Exercise their controls one at a time and check the draft,
   browser errors and Home Assistant logs.  Record disabled controls separately.
3. Establish a restorable static appearance.  Customise two different kinds of effect, save uniquely named
   copies and reopen each after a page reload.  Check the edited values before applying.
   An upload may replace an effect the Govee app stored under the same number; tell the light's owner first.
4. For each copy, check **Apply** against device readback, then restore and verify the static appearance.
   Preview with **Live** and check the device again.  Turn Live off and verify the last preview remains on the lamp.
   Restore the original appearance explicitly.  If a result is uncertain, check diagnostics before
   reloading or retrying.
5. Delete only the test copies.  Reload and compare the library with its original contents.
   Restore the recorded settings and ownership, then check connectivity on the original instance.
