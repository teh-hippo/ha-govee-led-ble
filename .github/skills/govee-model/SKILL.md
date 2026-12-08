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

## Moving a model over from master

`add <SKU>` for a model master ships, one model per branch, on any agent platform:

1. **Inputs from the operator:** the reference's location and, if one exists, a private brief for the model. Both
   stay outside the repository; never copy, quote or link them.
2. **Master is evidence, not a spec.** Read its code with `git show master:<path>` (`git grep -il <SKU> master`
   finds it). Nothing comes over unreviewed: names, fields and cruft are judged against the reference.
3. **Goldens from master:** `studio.json` and `tests/contract/fixtures/<sku>_effects.json` come from
   `tools/rebuild_baseline/` ([its README](../../../tools/rebuild_baseline/README.md), "A model's goldens from master").
   The effect-name fixture lists one identity per distinct rule outcome.
4. **Shared changes first, in their own commits.** When the model needs a block, writer, `Model` field or runtime
   behaviour that does not exist, add it generically before the model commit, with its own test, so it can land on
   `rebuild` alone. Never shape shared code around one model, and never edit another model to fit.
5. **Grade against the byte baseline.** Registering the model makes `tests/models/test_baseline.py` replay every
   identity master recorded for it. Trace each difference through master and the new code: a new-code mistake is
   fixed; a deliberate fix of an old bug (the reference disagrees with master) goes in `KNOWN_FAILURES` or
   `UNGRADED` with a reason in plain words. Never add an entry to make a test pass without that trace.
6. **Commit and report:** conventional commits (`feat: add the <SKU> model`), lines added and removed per commit, no
   push. The report lists each shared change, each baseline entry with its reason, and what is left `unchecked`.

## Done

- The model's checks, the whole suite and `make check-lint check-static` pass.
- The report starts `Result: PASS`, `FAIL`, `MIXED` or `BLOCKED`, then one sentence on what users notice, then the
  findings.
- Issues, PRs, pushes and comments need the operator's approval. `govee-resolve` promotes a model once its owner
  confirms it.
