# Agent instructions for `ha-govee-led-ble`

Start from the user's goal.  For faults, follow the [failing action](docs/evidence.md#start-here).
Use [govee-model](.github/skills/govee-model/SKILL.md) for model behaviour,
[govee-resolve](.github/skills/govee-resolve/SKILL.md) for issue closure and
[govee-rc](.github/skills/govee-rc/SKILL.md) for release candidates.

## Continue through the approved scope

Investigate facts.  Ask when intent, scope or approval is unclear.  Continue independent work.
Respect read-only requests and stop at the [requested stage](CONTRIBUTING.md#from-a-local-change-to-a-release-candidate).

## Public communication

Tell reporters what happened, what changed and what they can check.
Omit the reference from issues.  Elsewhere call it only "the reference".
Keep its name, study methods, vendor code and identifiers, private notes, external paths and credentials out of public text, files and commits.
Get approval before pushing and for the exact text of issues, PRs and comments before posting.

## Devices

Before a trial, identify the instance, lamp, actions, Bluetooth route and other devices it could interrupt.
Get approval for each lamp controlled and any collateral interruption.  Never test DreamView clear-members or delete.

## Git

Keep local rebase recovery refs outside `refs/heads/` and use `--no-update-refs` from the first invocation.
