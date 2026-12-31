# Contributing

## Requesting support or suggesting fixes

Open one [support request](.github/ISSUE_TEMPLATE/model-support.yml) per unregistered SKU.
For a listed model or shared fault, open a [bug report](.github/ISSUE_TEMPLATE/bug-report.yml).
Include the exact SKU unless the problem is model-independent.
Describe what happened and share sanitised diagnostics without device or account identifiers.

When merging duplicate reports, keep the active owner discussion.  Otherwise keep the original request.
Link the earlier threads and update feedback links.

## Adding a model

Every listed model has the same standing; there is no support tier or promotion step.
Document [known limits](docs/known-problems.md).
[Models](docs/models.md) explains how to write one.  New models ship through operator-published master candidates.
With [approval for the named request](.github/skills/govee-resolve/SKILL.md), close it on merge.  Later faults are bugs.
An unlisted protocol ID on a listed model is a separate support request.

## Repository non-goals

Runtime support excludes these features for every model:

- AI filters;
- Wi-Fi provisioning, cloud control, or account and network setup;
- on-device timers, countdowns or schedules (use Home Assistant automations);
- capturing or processing audio on the phone or host (the lamp's own music modes are in scope);
- continuous host-driven BLE streaming for real-time audio or animation;
- firmware or OTA updates;
- creating, clearing or deleting DreamView groups, or changing their members, which needs Govee's cloud
  (existing groups remain controllable);
- animated scene previews; or
- camera calibration that depends on Govee Wi-Fi or cloud services.

Decode-only Kaitai documentation remains in scope.

## Development

For a fresh setup, install Git, uv, [Kaitai](https://kaitai.io/#download-linux-deb)
0.11, [Node.js](.node-version) and a C toolchain, then run `make bootstrap`.
For missing WebKit libraries, run `npm --prefix frontend exec -- playwright install-deps webkit` as root.

Use `make protocol` after schema changes and `make frontend` for packaged Studio assets.

The [testing rules](AGENTS.md#testing) say what to run and when.  Hardware trials require [approval](AGENTS.md#devices).

## Code standards

Follow the [architecture](docs/architecture.md) and the [naming rules](docs/models.md#names).
Prefer Home Assistant APIs and keep blocking work off the event loop.
Translate errors at the Home Assistant boundary and keep private data out of logs.
Keep Studio compatible with Safari 15.6.

## Tests

Cover changed behaviour and relevant failure modes at the boundary users or callers see, once the design settles.
Prefer extending existing coverage over repeating cases for each device or issue.
Test a shared verb once, independent of models.  Remove model tests that only restate a declaration.
Synchronise on events or a virtual clock rather than sleeps.

Keep shipped SKUs in `tests/models/`.  For shared behaviour, select fixtures by capability.
Use `tests/lamps/` for synthetic devices and `frontend/tests/` for behaviour the client owns.

Prefer Home Assistant fixtures.  Use pytest workers for parallelism.

### What an upgrade touches

Exercise these paths on upgrade, not just on a clean install:

1. **Entity unique IDs:** keep the lower-case Bluetooth address without colons and the translation keys used for
   number IDs. A part's light uses `{addr}_{key}` and retains its hidden `{addr}_{key}_enabled` switch.
   H7020 and H705A retain the `{addr}_configured_strings` select; H7029 adds `{addr}_bulb_count`.  H705A retains `{addr}_refresh_installation`
   on protocol 1/1. Unexpected ID changes create `_2` entities and break automations.
2. **Effect names:** the `effect_list` labels, scene and music aliases and reserved names that automations call.
3. **Storage versions:** check exact versions, UUID and entry-ID keying.  Unsupported stores must remain untouched.
4. **DreamView claims:** members the earlier release disabled stay disabled; nothing touches private HA stores.
5. **Config-entry semantics:** the entry version, explicit model, H6102's identity keys and refusal of conflicting advertisements.
6. **Restore state:** brightness, colour and segments must restore on the first boot after upgrade.
7. **Panel path:** `ha-govee-led-ble/editor/<entry_id>` for bookmarks and the device page link.

Start with [contract tests](tests/contract/).  Record any untested upgrade scenario as a gap.

## From a local change to a release candidate

Keep changes local unless the operator requests another stage.
Follow the [approval rules](AGENTS.md#public-communication).
A request to merge includes **Validated master**, not publication.

1. **Local review.** [Review](docs/review.md) and [test](AGENTS.md#testing) the change.
   Another agent also reviews every change to shared code.
   Commit completed code changes locally.  Summarise user impact and remaining risks.
   Distinguish software evidence from hardware results.
2. **Pull request.** Name affected models and link bugs with `Refs #N` so they stay open until release.
   Resolve blocking findings and failing checks.  Rebase to resolve conflicts.  Use **Rebase and merge** only when requested.
3. **Validated master.** Verify that `Validate` passed for the exact `master` SHA after merging.
4. **Master RC.** Follow [govee-rc](.github/skills/govee-rc/SKILL.md) for dispatch approval.
   Finish by verifying the published package.  [Qualify the published tag](docs/release-candidates.md) separately on authorised devices.

## Releases

Python Semantic Release owns versions, release commits, tags and notes from Conventional Commits.
`feat`, `fix`, `perf`, `build` and breaking changes drive releases; documentation and maintenance alone leave versions unchanged.
Reserve `!` and `BREAKING CHANGE` for incompatible user behaviour, configuration, stored content or supported interfaces.
Describe what users lose or must change.  Internal restructuring alone is not breaking.
Only the operator authorises [publication](docs/release-publication.md).
