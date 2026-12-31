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

- The reference understands every model.  Never doubt it.  If a real lamp seems to disagree, we have made a
  mistake: in what we send, how we read the reply, or which lamp we think it is.  Find the mistake.
- If hard proof still leaves something unexplained, it is an anomaly, not a fault in the reference.
  Follow the reference unless the anomaly is listed in [anomalies](docs/anomalies.md), which defines hard proof.
  Only the owner approves an entry: show them the proof and stop.
- The reference may not offer everything its own messages can do.  We may offer more, within the limits below.
- Every route a user can reach is traced on both sides, ours and the reference's, and matches.
  If you cannot follow one all the way, it is unfinished: say where it stops, and never mark it matching.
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
- Models own their behaviour.  Everything particular to a lamp is written in its folder: limits, starting
  values, menus, labels and rules.  Write them there even when every lamp has the same ones.
- The exception is an effect the reference lists once for many lamps, such as `0 Fade`.  We list it once too.
  Each lamp's folder says which of these effects it offers, with their styles, limits and starting values.
  A lamp whose effect has another number or name writes its own.
- Shared code is a set of verbs, such as "send this colour" or "upload these layers".  A model picks a
  verb and gives it every particular.  A verb never supplies, guesses or falls back to one, and never
  asks which lamp it is working for.
  Example: `hopping(lights, brightness=Span(0, 50, 25), ...)` — "hopping" is the verb.  The range 0 to 50, starting at 25,
  belongs to the lamp.
- Follow the [sharing rules](docs/architecture.md#what-is-common-and-what-belongs-to-a-model).
- Studio never knows which model it is showing.  It acts only on the capabilities the integration sends it.
- Models never talk to Home Assistant.
- Follow the [naming rules](docs/models.md#names).
- Before calling any change finished, [review it yourself](docs/review.md) and report the result.

Do related work together and give each agent a different task.
Reuse an earlier finding only when it shows what was compared on both sides.
If asked only to look, change nothing.  Stop at the [requested stage](CONTRIBUTING.md#from-a-local-change-to-a-release-candidate).

## Testing

Make the planned edits first, then check them.
While working, run only quick checks on the area you are changing: lint, types and its own tests, even in shared code.
Save anything slow for the end: every test, every lamp, the browser, or a long script of your own.
Before starting one, check that the code loads.

Once the work is ready, run all of `make check`.
If it fails, fix it using quick checks, then run it all once more.
Report anything that failed or was skipped.

Run one pytest invocation at a time per checkout.  When agents share a checkout, one coordinates testing.

## Public communication

Tell reporters what happened, what changed and what they can check.
Omit the reference from issues.  Elsewhere call it only "the reference".
Keep its name, study methods, vendor code and identifiers, private notes, external paths and credentials out of public text, files and commits.
Get approval before pushing and for the exact text of issues, PRs and comments before posting.

## Devices

Before testing on a lamp, say which Home Assistant, which lamp, what you will do, which Bluetooth proxy it uses and
what else could be interrupted.  Get approval for each lamp and each interruption.  Never test DreamView clear-members or delete.

## Git

Before a rebase, save the old commit under `refs/recovery/`, never as a branch, and always rebase with `--no-update-refs`.
