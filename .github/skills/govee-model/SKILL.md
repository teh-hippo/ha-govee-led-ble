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
[migration](../../../docs/migration.md).

## Steps

1. **Identify:** SKU, product type, protocol IDs, what the lamp reaches and every reachable version check that
   changes what the lamp takes ([reference code that counts](../../../docs/models.md#reference-code-that-counts)).
2. **Brief:** every command, query, reply and capability the reference has for it. List each reference check as
   what it looks at and what it decides; the rules match that list one to one, never grouped because the current
   release grouped them. Say its connect reads (what the reference reads when adding the lamp and opening its page;
   we keep our standard order), and which are optional; what it keeps up to date afterwards; which parts it has; how
   each uploaded effect travels and starts; which registers it shows and how; whose scene names users know it by.
3. **Compare** with the model folder, its `.ksy` and the routes that use them; the rules against the brief's list of
   checks, where a rule doing two checks is a defect. For `repair`, start at the reported operation and identity and
   find the earliest divergence; someone other than the author traces it again before you call it the cause.
4. **Act:**
   - `add`: write the model's files as [models](../../../docs/models.md) says, `experimental=True` for a new model.
   - `repair`: fix the root cause where it lives (model data before shared code), with a test that fails without it.
   - `affirm`: change nothing; report.
5. **Findings:** each difference as `match`, `defect`, `missing support`, `evidence conflict`, `deviation` (we follow
   a lamp against the reference: a labelled rule and a known problem), `non-goal` or `unchecked`.

## Done

- The checks [CONTRIBUTING](../../../CONTRIBUTING.md#development) lists pass.
- Commit as conventional commits (`feat: add the <SKU> model`), with lines added and removed per commit, and no push.
- The report starts `Result: PASS`, `FAIL`, `MIXED` or `BLOCKED`, then one sentence on what users notice, then the
  findings, each shared change, and what is left `unchecked`.
- Issues, PRs, pushes and comments need the operator's approval. `govee-resolve` promotes a model once its owner
  confirms it.
