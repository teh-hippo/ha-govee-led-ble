# Agent instructions for `ha-govee-led-ble`

For faults, start with the [failing action](docs/evidence.md#start-here).
Use [govee-model](.github/skills/govee-model/SKILL.md) for model behaviour,
[govee-resolve](.github/skills/govee-resolve/SKILL.md) for issue closure and
[govee-rc](.github/skills/govee-rc/SKILL.md) for release candidates.

## Continue through the approved scope

Resolve technical questions from evidence.  Ask when the goal or scope is unclear.
Flag unrelated problems without expanding the task.

Correct behaviour to match the evidence.  Do not add migration or keep wrong behaviour for old installations.
After confirming a fault, check every identity and model that makes the same choice before calling it fixed.

## Models and shared code

- Every reachable route matches the reference and is traced on both sides.  Never accept an untraced route; get help.
- Anything offered that the reference lacks is a defect.
- A lamp's folder explains the lamp.  Its declaration names what happens, readable without opening shared code.
- Shared code is machinery.  It takes each lamp's choices as values, lists or small functions and never holds one,
  even a choice several lamps repeat.  If a lamp differs, change its folder.
- Models never talk to Home Assistant.
- Every shared change passes a [gate review](docs/review.md) before commit; each model ends with a model review.
- Follow the [sharing rules](docs/architecture.md#what-is-common-and-what-belongs-to-a-model) and [naming](docs/models.md#names).

Batch related work and give agents distinct tasks.  Reuse a finding only when it shows what was compared on both sides.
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
