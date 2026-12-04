# Known problems in the rebuild

Areas we know are wrong or unclear, kept so nothing is forgotten. Each entry says where it is and why it is wrong.
Remove an entry when it is fixed; do not mark it done.

## Studio (reworked once the first three models are in and the model structure is settled)

- **Effect rules exist twice:** `effects/content.py` and `frontend/src/validation.ts`. The integration must own them alone.
- **The panel knows about specific models:** SKU names in six frontend files, per-model editors (H60B0, H7025,
  projector) and `native-effect-policies.ts`; the H60B0 editor has its segment count (8) written in. The integration
  should describe the model; the panel should have screens per feature, never per model.
- **The panel re-checks everything the integration sends:** about 2,900 lines of TypeScript decoders.
- **Nothing proves the panel and the integration agree:** the frontend test data comes from a script that builds what
  it thinks the integration sends (`tools/generate_frontend_contract_fixtures.py`, which still imports master-only
  modules, so `make check` and CI fail). It is not kept in git and covers master's models. A second, separate check
  (`tests/contract/test_studio.py`) compares against an old master snapshot.
- **Version machinery:** four version numbers kept in step by hand (`studio/contracts.py`, `frontend/src/contracts.ts`)
  plus an asset loader and manifest. Goal: one version, the integration's own.
- **Studio is off unless a model remembers to turn it on** (`Model.studio_categories` defaults to empty). Every
  model must state it.
- **The Studio websocket accepts consent fields and ignores them** (`route`, `authority`).

## Models

- **Variants have catch-alls:** `vocab.Model.revisions` is documented as "first match wins; the last is a catch-all".
  H617A's `legacy` takes any known identity not matched above, and `pending` sends commands before the identity is
  known. Every identity must land in exactly one variant, or nothing is sent.
- **H617A's variant thresholds were written for 1.x firmware and hardware**, but the only H617A we have seen reports
  firmware 3.02.24 and hardware 3.01.01. It lands in `modern` only because 3 is greater than 1.
- **`Revision` is to be renamed `Variant`.**
- **The older H617A scene conversion is in shared code behind a flag** (`if geometry.v0` in
  `protocol/writers/effect_bodies.py`). Formats should be named inputs; conversions should be named after the format.
- **The protocol ID is read from advertisements but nothing uses it yet**; it becomes an input to variant choice.

## Layers

- **`effects/compiler.py` imports `runtime.intents`**, an upward import.
- **Layer rules are not enforced**; import-linter is planned.

## Docs and tooling

- **README.md describes master.** It must be rewritten before merge.
- **CONTRIBUTING.md still uses master's "profile" and "grammar" wording**; the Govee skills describe master. Both are
  rewritten at lock-in.
- **There is no scene catalogue refresh tool.**
