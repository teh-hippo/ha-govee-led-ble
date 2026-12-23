# Agent instructions for `ha-govee-led-ble`

## Start with the task

Independent protocol reviewers start with the [review sequence](docs/evidence.md#independent-review).
Defer the checks below until they have recorded independent expectations.

- Before changing an area, check its [known problems](docs/known-problems.md), [architecture](docs/architecture.md#1-principles)
  and applicable [development and review standards](CONTRIBUTING.md#development).
- Start any fault from the failing user action with the [investigation guide](docs/evidence.md#start-here), and
  check [compatibility](docs/compatibility.md) when existing users could be affected.
- For model behaviour, including shared changes and audits, follow [govee-model](.github/skills/govee-model/SKILL.md).
- For [issue triage](CONTRIBUTING.md#requesting-support-or-suggesting-fixes), [closure](.github/skills/govee-resolve/SKILL.md)
  or [candidate publication](.github/skills/govee-rc/SKILL.md), use the corresponding procedure.

## Continue through the approved scope

Investigate technical uncertainty rather than asking the operator to settle facts.
Ask about product choices, scope, deliberate deviations and approvals.  Hold only the affected work.
Report milestones without pausing independent work.
Stop when the [requested stage](CONTRIBUTING.md#from-a-local-change-to-a-release-candidate) is complete,
the operator pauses work or nothing approved can proceed.
A passing check does not approve the next stage.  When the next stage needs approval, such as pushing and opening
a PR after local review, ask for it with a recommendation instead of ending on a report.

For long tasks, keep a private handoff: scope and limits, decisions, verified work, remaining work in order,
blockers and the next action.  Resume there; revisit settled findings only when their assumptions change.

## Improve the process as you go

Before handoff, consider what would have prevented rework.  Fix the implementation first, then strengthen
an existing check or simplify the owning guide.  Add an agent rule only if those cannot prevent recurrence.
Remove superseded guidance and verify against the original case.  For read-only work, report rather than edit.

## Public communication

Write to the reporter as the maintainer: what happened, what changed and what they can check.
Keep technical detail that helps them.  Skip stock greetings, internal workflows and test names.  Omit the reference from issue discussions.
Elsewhere use only "the reference".  Never publish its name, study methods, vendor code or identifiers,
private notes, external filesystem paths or credentials, including in files and commits.
Obtain approval before pushing and for the exact public text of issues, PRs and comments before posting.

## Devices

Before a trial, identify the instance, lamp, actions, Bluetooth route and other devices it could interrupt.
Get approval for each lamp controlled and any collateral interruption.  Never test DreamView clear-members or delete.

## Git

Keep local rebase recovery refs outside `refs/heads/` and use `--no-update-refs` from the first invocation.
