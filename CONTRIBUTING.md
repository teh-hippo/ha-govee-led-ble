# Contributing

## Requesting support or suggesting fixes

Open one [support request](.github/ISSUE_TEMPLATE/model-support.yml) per unregistered SKU.
For a listed model or shared fault, open a [bug report](.github/ISSUE_TEMPLATE/bug-report.yml).
Include the exact SKU unless the problem is model-independent.
Describe what happened and share sanitised diagnostics without device or account identifiers.

When merging duplicate reports, keep the active owner discussion or the original request.
Link the earlier threads and update feedback links.

## Adding a model

Every listed model has the same standing; there is no support tier or promotion step.
Listing does not prove every feature or firmware was tested on hardware.  Document [known limits](docs/known-problems.md).
New models ship through operator-published master candidates.
Check the [historical baseline gate](docs/compatibility.md#the-byte-baseline) before admission.
Close the model's request from the PR that adds it.  Owners report later problems as bugs.
An unfamiliar protocol ID on a known model is a separate revision report.

## Repository non-goals

Runtime support excludes these features for every model:

- AI filters;
- Wi-Fi provisioning, cloud control, or account and network setup;
- on-device timers, countdowns or schedules (use Home Assistant automations);
- phone or host microphone capture, or audio-derived control;
- continuous host-driven BLE streaming for real-time audio or animation;
- firmware or OTA updates;
- animated scene previews; or
- camera calibration that depends on Govee Wi-Fi or cloud services.

Decode-only Kaitai documentation remains in scope.

## Development

Reuse a prepared environment.  For a fresh setup, install Git, uv, [Kaitai](https://kaitai.io/#download-linux-deb)
0.11, [Node.js](.node-version) and a C toolchain, then run `make bootstrap`.
For missing WebKit libraries, run `npm --prefix frontend exec -- playwright install-deps webkit` as root.

Prefer LSP for symbols and `rg` for text.  Batch related changes across [models and callers](docs/models.md#refactoring-and-behavioural-fixes).
Use `make protocol` after schema changes and `make frontend` for packaged Studio assets.

Settle the design before adding regression tests.  Check integrated work at meaningful milestones.
Run `make check` on the final code.  If a [stage](Makefile#L86-L122) fails, resume there when earlier results still apply.
Report any gaps.  Hardware trials require [approval](AGENTS.md#devices).

## Code standards

Follow the [architecture](docs/architecture.md#1-principles).  Kaitai owns wire layouts, models own device behaviour
and the integration runs those declarations.  Treat commands and replies separately.
Keep shared code typed and direct.  Explain non-obvious constraints.

Prefer Home Assistant APIs and keep blocking work off the event loop.
Translate errors at the Home Assistant boundary and keep private data out of logs.
Keep Studio compatible with Safari 15.6.

## Tests

Cover changed behaviour and relevant failure modes at the boundary users or callers see.
Prefer extending existing coverage over repeating cases for each device or issue.
Synchronise on events or a virtual clock rather than sleeps.

Keep shipped SKUs in `tests/models/`.  For shared behaviour, select fixtures by capability.
Use `tests/lamps/` for synthetic devices and `frontend/tests/` for behaviour the client owns.

Prefer Home Assistant fixtures.  Run one pytest process per checkout with workers for parallelism.
When agents share a checkout, one coordinates testing.

## Review and change design

Scale review to the risk of the change.  Trace affected callers and fix the cause.
Review related changes together and revisit conclusions only when their assumptions change.

For model behaviour, follow the [independent review guidance](docs/evidence.md#independent-review).
Review each distinct behaviour once and verify which models select it.
For new models, check the [implementation scope](docs/models.md#approval-boundaries).

## From a local change to a release candidate

Keep changes local unless the operator requests another stage.
Follow the [approval rules](AGENTS.md#continue-through-the-approved-scope).
A request to merge includes **Validated master**, not publication.

1. **Local review.** [Review](#review-and-change-design) the change and run the [applicable checks](#development).
   A brief summary is enough for routine edits.  For behaviour changes, commit locally and explain the user impact
   and remaining risks.  Distinguish software evidence from hardware results.
2. **Pull request.** Name affected models and link bugs with `Refs #N` so they stay open until release.
   Resolve blocking findings and failing checks.  Rebase to resolve conflicts.  Use **Rebase and merge** only when requested.
3. **Validated master.** Verify that `Validate` passed for the exact `master` SHA after merging.
4. **Master RC.** Follow [govee-rc](.github/skills/govee-rc/SKILL.md) for dispatch approval.
   Finish by verifying the published package.  [Qualify the published tag](docs/release-candidates.md) separately on authorised devices.
   A local hardware run does not establish which package was installed.

## Releases

Python Semantic Release owns versions, release commits, tags and notes from Conventional Commits.
`feat`, `fix`, `perf`, `build` and breaking changes drive releases; documentation and maintenance alone leave versions unchanged.
Reserve `!` and `BREAKING CHANGE` for incompatible user behaviour, configuration, stored content or supported interfaces.
Describe what users lose or must change.  Internal restructuring alone is not breaking.
Only the operator authorises [publication](docs/release-publication.md).
