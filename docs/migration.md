# Migration from master

**Migration only.** This guide covers moving existing models and user data from `master` to `rebuild`.
The [architecture](rebuild/architecture.md) and [model guide](models.md) define the lasting design.
Delete this guide when the migration is done.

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
change; check when migrating each model.

## Deferred: what keeps master's users working

No model carries any of this.

- **Effect names:** master's scene aliases (`Scene: X`, `X [Scene]`, `Built-in` forms), legacy music slugs and the
  reserved names; automations call these.
- **Scene names from other catalogues:** H617E users know some scenes by H617A's names.
- **Saved Studio items** made for another model, those stored under model-named kinds (`h617a_painted`,
  `h6179_single_diy`, …; the design names kinds for their shape), and stored effect names that collide with built-ins.

## Remaining gates

Framework, hardware qualification (`H617A`, `H618A`, `H6199`), full per-identity byte baseline capture and the Studio
rework are complete. Remaining before merge:

1. **Remaining models:** migrate the remaining models onto `rebuild`, each checked against the reference, the byte
   baseline and `tests/models/check.py` (stopping at the settings gate when a model introduces unbuilt dialect,
   geometry or Bluetooth-name identity shapes such as `H6125`, `H705A` or `H6181`).
2. **Deferred upgrade compatibility:** wire legacy effect-name aliases, cross-catalogue scene names and saved Studio
   item migrations above.
3. **Final audit:** per-model `govee-model affirm`, the [issue cases](migration-issue-cases.md), and deleting the
   baseline tool and this file.

## The byte baseline

During migration, every model must match the byte baseline. Each mismatch is traced through old and new code and
resolved as either a new-code mistake or a deliberate fix of an old bug. At the audit gate, `govee-model affirm`
checks each model against the evidence. After that the baseline is deleted. See [tools/rebuild_baseline](../tools/rebuild_baseline/README.md).

## What an upgrade touches

These are where an existing install can change; each is helped individually when it matters:

1. **Entity unique IDs:** keep the lower-case Bluetooth address without colons and the translation keys used for
   number IDs. A part's light uses `{addr}_{key}` and retains its hidden `{addr}_{key}_enabled` switch.
   The old configured-strings select is currently removed as a legacy entity; check its upgrade path when
   string-light models move over. Unexpected ID changes create `_2` entities and break automations.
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
exposes). The retired per-area and per-SKU counts are in earlier versions of
[`docs/migration-issue-cases.md`](migration-issue-cases.md); use `git log -- docs/migration-issue-cases.md` to find them.
