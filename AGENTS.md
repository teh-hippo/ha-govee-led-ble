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

- Every reachable route matches the reference and is traced on both sides.
  An untraced route is unfinished: report the missing link; never mark it matching.
- Match everything the reference offers.  Anything we lack is a defect: implement it, unless it is a
  [repository non-goal](CONTRIBUTING.md#repository-non-goals).
- The reference decides which messages an identity takes.  An identity is the model, protocol ID, firmware and
  hardware together.
- We may offer more choices than the reference's screens do, but only by changing values inside a message that the
  reference sends to that identity:
  - the meaning of each value we change is known;
  - each value stays within what the reference sends or allows for that identity in that message, and the lamp's
    folder states that limit;
  - the reference does not deliberately withhold that feature from that identity.
- Anything else we offer beyond the reference is a defect.
- A model is done only when [every check in govee-model](.github/skills/govee-model/SKILL.md#when-a-model-is-done) holds.
  Passing tests, hardware tests, "matches except untraced" and "missing but recorded" are not done.
- A lamp's folder explains the lamp.  Its declaration names what happens, readable without opening shared code.
- Shared code holds no lamp choice.  If a lamp differs, change its folder and follow the
  [sharing rules](docs/architecture.md#what-is-common-and-what-belongs-to-a-model).
- Studio never knows which model it is showing.  It acts only on the capabilities the integration sends it.
- Models never talk to Home Assistant.
- Follow the [naming rules](docs/models.md#names) and the [review standard](docs/review.md).
- Before calling any change finished, do the [self-review](docs/review.md#self-review) and report its result.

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
