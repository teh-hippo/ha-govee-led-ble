---
name: govee-model
description: >-
  Add, repair or affirm a Govee BLE model: reverse engineer how the lamp behaves, compare it with what the integration
  ships, and act on every difference.
license: MIT
---

# govee-model

Argument: `add <SKU>`, `repair <issue or SKU>` or `affirm <SKU>`, with an identity (firmware, hardware, protocol ID) if known.

One job behind three entries: reverse engineer the lamp, compare it with what we ship, then act on the differences.

## Read first

[AGENTS.md](../../../AGENTS.md) and the documents it lists, [models](../../../docs/models.md) (it owns the evidence
rules), `models/vocab.py` and the closest existing model. Moving a model over from master: also
[migration](../../../docs/migration.md). Use LSP or `grep` to locate symbols and checks before reading files, then read
narrow line ranges.

## Steps

1. **Identify:** SKU, product type, protocol IDs, what the lamp reaches starting from the reference's device-list
   registration (which screen and controller this product type actually opens, before reading family helpers: `master`
   and older notes often cite unrouted screens) and every reachable version check that changes what the lamp takes
   ([reference code that counts](../../../docs/models.md#reference-code-that-counts)).
2. **Brief:** every command, query, reply and capability the reference has for it. List each reference check as
   what it looks at and what it decides; the rules match that list one to one, never grouped because the current
   release grouped them. Say its connect reads (only identity and state reads our rules or state use, in our standard
   order; exposed registers come from `Model.setting_reads`, and never query Wi-Fi MAC, serial numbers or Wi-Fi
   versions no rule checks), and which are optional; what it keeps up to date afterwards; which parts it has; how
   each uploaded effect travels and starts; whose scene names users know it by; and a **Settings & Diagnostics table**
   comparing three columns (the reference's reachable screen and device settings, `master`, and `vocab.Control`) with
   exact write opcodes, read domains/selectors and allowed values.
3. **Compare** with the model folder, its `.ksy` and the routes that use them; the rules against the brief's list of
   checks, where a rule doing two checks is a defect. For `repair`, start at the reported operation and identity and
   find the earliest divergence; someone other than the author traces it again before you call it the cause.
4. **Act:**
   - `add`: write the model's files as [models](../../../docs/models.md) says, `experimental=True` for a new model.
   - `repair`: fix the root cause where it lives (model data and `<sku>.ksy` before shared code, removing any
     unrouted `.ksy` domains alongside rule fixes), with a test that fails without it.
   - `affirm`: change nothing; report.
   - Scope gate: adding or repairing a model normally touches `models/<sku>/`, `manifest.json`, `README.md`,
     `services.yaml`, `strings.json` and `translations/en.json`, `protocol/blocks/`, `protocol/writers/`,
     `protocol/converters.py`, `models/` presets, `docs/rebuild/known-problems.md`, and `tests/fake_lamp.py` (plus
     `tests/models/test_baseline.py` during migration). Stop and ask (returning `Result: BLOCKED` with the reference
     evidence) before adding new `Model` fields, `Control` or `Register` entries in `models/vocab.py`, or mechanics in
     `runtime/`, `effects/`, `studio/`, `frontend/`, `protocol/frame.py`, `protocol/transport.py`, platform files
     (`select.py`, `switch.py`, `sensor.py`, `number.py`, `button.py`, `__init__.py`), or `UNGRADED` /
     `KNOWN_FAILURES` edits for settings in `tests/models/test_baseline.py`. Also stop and return `Result: BLOCKED`
     whenever: (1) the reference or `master` has a setting not in `vocab.Control`; (2) `master` shipped a setting that
     the reference's routed screens do not expose (or vice versa); or (3) an existing `Control` in `vocab.py` has
     different options, entity kind or wire semantics from what the reference shows for this SKU.
   - Treat `tests/models/check.py` failures as evidence alarms, never invariants to weaken: re-trace reachability from
     the device-list entry (or verify on a real lamp) before proposing any change to `check.py` or `Model`.
5. **Findings:** each difference as `match`, `defect`, `missing support`, `evidence conflict`, `deviation` (we follow
   a lamp against the reference: a labelled rule and a known problem), `non-goal` or `unchecked`.

## Done

- When files change (`add` and `repair`, not read-only `affirm`):
  - Run `uv run --no-sync pytest tests/models/ -q` while iterating, and `make check-core` for model-only worktrees (or
    full `make check` when frontend, studio or shared layers change, and always on `rebuild` merges;
    [CONTRIBUTING](../../../CONTRIBUTING.md#development)).
  - Run one independent `code-review` pass after automated checks pass (checking reachability from the device-list
    entry, any shared change, [models](../../../docs/models.md) layout rules, and baseline or known-problems entries);
    fix valid findings and re-run the check gate without looping repeated review passes.
  - Commit as conventional commits (`feat: add the <SKU> model`), with lines added and removed per commit, and no push.
- The report starts `Result: PASS`, `FAIL`, `MIXED` or `BLOCKED`, then one sentence on what users notice, then the
  findings, each shared change, and what is left `unchecked`.
- Issues, PRs, pushes and comments need the operator's approval. `govee-resolve` promotes a model once its owner
  confirms it.
