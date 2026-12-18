# Agent instructions for `ha-govee-led-ble`

## Read before planning

1. [Architecture](docs/architecture.md): principles (§1), layers, terms and design.
2. [Known problems](docs/known-problems.md): what is knowingly wrong; check it before changing an area.
3. [CONTRIBUTING](CONTRIBUTING.md): commands, [code standards](CONTRIBUTING.md#code-standards),
   [tests](CONTRIBUTING.md#tests) and [review](CONTRIBUTING.md#review-and-change-design). Every change meets them.
4. [Models](docs/models.md): files and approvals.  Start model investigations with [evidence](docs/evidence.md)
   and check [compatibility](docs/compatibility.md) for existing users.

For model work, follow [govee-model](.github/skills/govee-model/SKILL.md) on any agent platform.

## Continue through the approved scope

Models, investigations and commits are steps, not stopping points.  Record findings privately and report milestones
without pausing.  Investigate gaps.  If a decision is needed, hold only the affected change and continue independent work.
Stop when the [requested stage](CONTRIBUTING.md#from-a-local-change-to-a-release-candidate) is complete,
the operator pauses work or nothing approved can proceed.
A passing check does not approve the next stage.  When the next stage needs approval, such as pushing and opening
a PR after local review, ask for it with a recommendation instead of ending on a report.

For long tasks, keep a private handoff: scope and limits, decisions, verified work, remaining work in order,
blockers and the next action.  Resume there; revisit settled findings only when their assumptions change.

## Work from the user action

Use the [four responsibilities](docs/architecture.md#1-principles) and
[investigation guide](docs/evidence.md#start-here) to locate the first discrepancy.
For the [handoff to master and RC](CONTRIBUTING.md#from-a-local-change-to-a-release-candidate),
state the last verified stage and the next blocker or approval.  Do not start publication from a merge.

## Improve the process as you go

Correct misleading guidance when you find it.  At the end of each investigation or model addition, before
handoff, ask what caused rework, needed an operator correction or escaped the usual checks.  What would have
caught it earlier?  If the lesson applies beyond this case, make the smallest useful improvement in the same
change: fix the owning guide, simplify a step or strengthen an existing check.  Remove superseded guidance.
Verify the improvement against the case that revealed it.  Do not turn a single model's behaviour into a
general rule or add paperwork when nothing needs changing.  For read-only work, report the improvement instead.

## Never write

In the repository, commits, issues and PRs: never name the app studied for the protocol or say how it was studied;
call it "the reference". No vendor code, vendor identifiers, private notes or paths outside the repository. No
credentials. Commits stay local until the operator approves a push.  The operator approves public text (issues, PRs,
comments) before it is posted.

## Devices

Never control a lamp without the operator's approval for that lamp. Never test DreamView clear-members or delete.

## Git

Keep local rebase recovery refs outside `refs/heads/` and use `--no-update-refs` from the first invocation.
