# Known problems in the rebuild

Areas we know are wrong or unclear, kept so nothing is forgotten. Each entry says where it is and why it is wrong.
Remove an entry when it is fixed; do not mark it done.

## Studio (reworked once the first three models are in and the model structure is settled)

- **Effect rules exist twice:** `effects/content.py` and `frontend/src/validation.ts`. The integration must own them alone.
- **The panel packs layer flags with bit masks** (`frontend/src/advanced-effect-model.ts`), duplicating the schema's
  bit fields; the Studio document format should carry the fields by name.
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
- **The Studio websocket accepts consent fields and ignores them** (`route`, `authority`).

## Models

- **The golden fixtures still use master's labels** `modern` and `pending` (`tests/contract/fixtures`,
  `tools/rebuild_baseline/baseline.json` "revisions"); the tests map each label to an identity.
- **The older H617A scene conversion is in shared code behind a flag** (`if geometry.v0` in
  `protocol/writers/effect_bodies.py`). Formats should be named inputs; conversions should be named after the format.
- **H618A read-back layouts come from master's unqualified schemas**, except four per page on 3/1 with hardware
  3.08.01, which master observed on a real lamp. The colour-only page (0xa2) and three per page are unobserved, and
  H618A's scene-mode reply is assumed to match the H617A's zero padding.
- **No lamp yet tests a protocol ID query**: identity takes the protocol ID from advertisements only.
- **The early command language (H6199 on protocol 1/1) has no device evidence.** Its brightness register, colour and
  music selectors, A1 uploads and their acknowledgement, and its colour-only pages match the previous release byte
  for byte, but that release built them from speculative schemas never confirmed on hardware. The `0xfe` before each
  A1 palette DIY body is kept as an unexplained constant.
- **Scenes that share a selector are told apart only by what was asked.** On the early language every uploaded scene
  of a type runs through one selector, so the mode reply cannot say which. The light shows the scene it last asked
  for; after a restart, or when the lamp was changed elsewhere, it shows no effect and the scene code.
- **H6199 is missing DreamView** (contract §3, §4 and §5): its services, storage and entry handover.
- **Camera controls rest on one lamp's tests.** The strip direction, camera position and gradient registers and the
  camera status were tested on one identity only, and the previous release offered them nowhere else; absent and
  incompatible camera states have never been seen. Other identities keep the entities' registry rows but get no
  entities.
- **Video settings are written, never read back.** A video profile sends its mode, white balance, edge brightness and
  blank screen, and the mode reply confirms the mode alone. The previous release read every setting first, so a
  profile without a blank-screen policy kept the lamp's own; the rebuild sends the policy observed on a lamp (same
  tone, 10 s and 120 s) instead. A profile asking for sound effects off is not refused on a lamp without them, as it
  was: off is what such a lamp does.

## Research

- **H6199 white balance, relative brightness, blank screen and camera controls:** master decides them from the Wi-Fi
  chip's versions as well as firmware and hardware. That may be wrong; find what the reference actually decides them
  by, in the terms of architecture §3.1. Until then the Wi-Fi versions are not read, and the rules gate on firmware,
  hardware and protocol ID alone, so a lamp whose Wi-Fi chip master would have refused is sent them.
- **Some models are told which protocol the controlling side supports after a firmware update**, so their protocol
  ID can change. None of the first three models is among them; check when migrating the others.

## Skills

- **The add, audit and fix skills must define what supporting a model means:** every protocol ID the reference lists,
  every identity-dependent rule (firmware, hardware, chip, protocol ID) and the evidence for each. An unlisted
  protocol ID in the field is a miss to fix, not a normal case.

## Layers

- **Layer rules are not enforced**; import-linter is planned.

## Docs and tooling

- **README.md describes master.** It must be rewritten before merge.
- **CONTRIBUTING.md's Architecture section and the Govee skills describe master** (each carries a banner saying so;
  AGENTS.md points design questions at the rebuild docs). Both are rewritten at lock-in.
- **There is no scene catalogue refresh tool.**
