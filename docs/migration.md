# Migration from master

**Migration only.** Everything here helps move models and users over from master. It is not design or standard.
Delete this file when the migration is done.

## Moving a model over from master

`add <SKU>` for a model master ships, one model per branch, on any agent platform:

1. **Inputs from the operator:** the reference's location and, if one exists, a private brief for the model. Both
   stay outside the repository; never copy, quote or link them.
2. **Master is evidence, not a spec.** Read its code with `git show master:<path>` (`git grep -il <SKU> master`
   finds it). Nothing comes over unreviewed: names, fields, schemas and cruft are judged against the reference.
3. **No migration parts.** Nothing that keeps master's names or data working (other catalogues' scene names,
   effect-name aliases, recorded name lists) goes in a model; that is deferred work (below).
4. **Shared changes first, in their own commits.** Keep one-off specs in `models/<sku>/__init__.py` until a second
   model shares them unchanged. When two or more models share a block, writer, converter or preset that does not exist,
   add it generically before the model commit, with its own test, so it can land on `rebuild` alone; stop and confirm
   with the operator before adding new `Model` fields or runtime/effect/studio mechanics. Never shape shared code
   around one model, and never edit another model to fit.
5. **Grade against the byte baseline.** Registering the model makes `tests/models/test_baseline.py` replay every
   identity master recorded for it (`tools/rebuild_baseline/baseline.json` stores expectations under
   `full[sku]["declared"]` and per-identity deltas under `revisions[label]["changed" | "removed"]`). Trace each
   difference through master and the new code: a new-code mistake is fixed; a deliberate fix of an old bug (the
   reference disagrees with master) goes in `KNOWN_FAILURES` or `UNGRADED` with a reason in plain words, never in
   `docs/rebuild/known-problems.md` (which tracks only `rebuild`'s own gaps and hardware deviations). Never add an
   entry to make a test pass without that trace. When the reference contradicts an already-migrated sibling model,
   report the contradiction in Findings without editing the sibling unasked.
6. **Support status:** a model moving over keeps its support status.
7. **Commit and report:** conventional commits (`feat: add the <SKU> model`), lines added and removed per commit, no
   push. The report lists each shared change, each baseline entry with its reason, and what is left `unchecked`.

Some models are told which protocol the controlling side supports after a firmware update, so their protocol ID can
change. None of the first three models is among them; check when migrating the others.

## Deferred: what keeps master's users working

No model carries any of this.

- **Effect names:** master's scene aliases (`Scene: X`, `X [Scene]`, `Built-in` forms), legacy music slugs and the
  reserved names; automations call these.
- **Scene names from other catalogues:** H617E users know some scenes by H617A's names.
- **Saved Studio items** made for another model, those stored under model-named kinds (`h617a_painted`,
  `h6179_single_diy`, …; the design names kinds for their shape), and stored effect names that collide with built-ins.

## Gates

1. **Framework:** layers, blocks, runtime components, H617A model only. Unit tests green.
2. **H617A checkpoint (formal):** mounted on HA dev and fully working on hardware, including `apply_custom_effect` and
   Live apply/cancel through the existing WebSocket API. Needs the operator's approval.
3. **H618A and H6199** on hardware. Revisit every decision made so far.
4. **Proving set:** first capture full per-identity baseline bytes for every model (the
   baseline held them for 3 of 48, hashes only for the rest). Then migrate one model per gap the first three left,
   each matched byte for byte: another write dialect (H6125), independent light sources (H60A6), configured strings
   and installed IC count (H705A) and identity from the Bluetooth name, under which the reference reads the
   protocol ID or not (H6181).
5. **Lock-in:** the decisions in the architecture become final.
6. **Bulk migration:** all remaining models in one pass, checked against the byte baseline and the generic consistency test.
7. **Studio rework.**
8. **Audits:** per-model comparison with master, the [issue cases](migration-issue-cases.md), delete the baseline tool.

## The byte baseline

During migration, every model must match the byte baseline. Each mismatch is traced through old and new code and
resolved as either a new-code mistake or a deliberate fix of an old bug. At the audit gate, `govee-model affirm`
checks each model against the evidence. After that the baseline is deleted. See [tools/rebuild_baseline](../tools/rebuild_baseline/README.md).

## What an upgrade touches

These are where an existing install can change; each is helped individually when it matters:

1. **Entity unique IDs:** the switch-suffix swaps, number IDs derived from translation keys, the
   configured-strings select and the lower-case colonless address. Drift creates `_2` entities and breaks automations.
2. **Effect names:** the `effect_list` labels, scene and music aliases and reserved names that automations call.
3. **Storage versions:** the effect stores across versions, the migration backup, UUID and entry-ID keying. A newer
   version blocks rollback.
4. **DreamView claims:** members the earlier release disabled stay disabled; nothing touches private HA stores.
5. **Config-entry semantics:** the entry version, the earlier option precedence, model inference from the title,
   H6102's identity keys and the advertised-model auto-migration that rewrites registries.
6. **Restore state:** brightness, colour and segments must restore on the first boot after upgrade.
7. **Panel path:** `ha-govee-led-ble/editor/<entry_id>` for bookmarks and the device page link.

The tests that guard an upgrade are in `tests/contract/`; which of them stay is decided with the test rewrite.

## Snapshots kept in git history

Three documents described master as it stood on 2026-12-03 and were retired once their live content moved on. Read
them with `git show <commit>:<path>`, using the last commit that held each (`git log --diff-filter=D -- <path>`):
`docs/rebuild/survey.md` (per-SKU capability matrix, Kaitai inventory, model-specific code in master),
`docs/rebuild/compatibility-contract.md` (config entries, entities, services, storage and the Studio API master
exposes) and the issue-case tables' per-area and per-SKU counts.
