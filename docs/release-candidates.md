# Release candidates

Start from an exact published candidate that contains the change.
This guide covers installation and hardware qualification, not publication.

## Installing and qualifying a candidate

1. Confirm the target Home Assistant instance, approved actions and each device's firmware and hardware.
   Capture the running version and a restorable device baseline, including saved mode and settings when the light is off.
2. Refresh the integration in **Settings > Marketplace** and select the exact tag in the download/redownload selector.
   For automated installation, call `update.install` with that tag as `version`.
   The prerelease preference changes update prompts, not exact-version selection.
3. Restart Home Assistant when authorised.
   Verify the running version on the integration entry in **Settings > Devices & services**, or `integration_version` in Effect Studio `info`, after restart.
   If restart is deferred, report the installed and running versions separately.
4. Exercise the affected workflows.
   Require fresh device readback where available, not optimistic state.
   For write-only paths, record completed delivery or acknowledgement and any independent visible observation separately.
5. Restore device state even after a failed check and verify it by available independent observation.
   If the baseline is not restorable, stop before changing it.
   Report the exact running version, commit, checks, blocked or unverified items, and cleanup result.
   Keep diagnostics private.

For publication and recovery procedures, follow [release publication](release-publication.md).
