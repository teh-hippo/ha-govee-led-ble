---
name: govee-model
description: >-
  Add, repair or affirm a Govee BLE model: reverse engineer how the lamp behaves, compare it with what the integration
  ships, and act on every difference.
license: MIT
---

# govee-model

Argument: `add <SKU>`, `repair <issue or SKU>` or `affirm <SKU>`, with a revision if known.

One job behind three entries: reverse engineer the lamp, compare it with what we ship, then act on the differences.

## Read first

[AGENTS.md](../../../AGENTS.md) and the documents it lists, [models](../../../docs/models.md), `models/vocab.py` and
the closest existing model.

## Evidence

- **Reverse engineer first.** Static analysis of the reference app is the protocol's truth: its frames, when it reads
  and writes, what it trusts, how it tells lamps apart. The operator gives its location and a map of where to start;
  the map is never a limit, and you extend it with what you learn.
- **Authority:** a real lamp, then the reference, then our code. A test or a profile flag proves software, not a lamp.
- **Byte-compare before calling anything a match.** Without evidence a claim is `unchecked`, never a match.
- **Our own words.** No pasted vendor code or vendor identifiers in the repo, issues or PRs.
- **No blobs.** Every value sent is a named setting the schema writes; a byte string to decode is unfinished work.

## Steps

1. **Identify:** SKU, product type, protocol IDs, the screen the lamp opens and every reachable version check that
   changes what the lamp takes ([reference code that counts](../../../docs/models.md#reference-code-that-counts)).
2. **Brief:** every command, query, reply and capability the reference has for it. List each reference check as
   what it looks at and what it decides; the rules match that list one to one, never grouped because the current
   release grouped them. Say its
   connect reads (what the reference reads when adding the lamp and opening its page; we keep our standard order),
   and which are optional; what it keeps up to date afterwards; which
   parts it has; how each uploaded effect travels and starts; which registers it shows and how; whose scene names
   users know it by.
3. **Compare** with the model folder, its `.ksy` and the routes that use them; the rules against the brief's list of
   checks, where a rule doing two checks is a defect. For `repair`, start at the reported
   operation and identity and find the earliest divergence; a fresh agent traces it again before you call it the cause.
4. **Act:**
   - `add`: write the model's files as [models](../../../docs/models.md) says, `experimental=True` for a new model; a model moving over from earlier code keeps its support status.
   - `repair`: fix the root cause where it lives (model data before shared code), with a test that fails without it.
   - `affirm`: change nothing; report.
5. **Findings:** each difference as `match`, `defect`, `missing support`, `evidence conflict`, `deviation` (we follow
   a lamp against the reference: a labelled rule and a known problem), `non-goal` or `unchecked`.

## Done

- The model's checks, the whole suite and `make check-lint check-static` pass.
- The report starts `Result: PASS`, `FAIL`, `MIXED` or `BLOCKED`, then one sentence on what users notice, then the
  findings.
- Issues, PRs, pushes and comments need the operator's approval. `govee-resolve` promotes a model once its owner
  confirms it.
