# Known problems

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
  it thinks the integration sends (`tools/generate_frontend_contract_fixtures.py`, which imports modules that no
  longer exist, so `make check` and CI fail). It is not kept in git and covers a different set of models. A second,
  separate check (`tests/contract/test_studio.py`) compares against a fixed snapshot.
- **Version machinery:** four version numbers kept in step by hand (`studio/contracts.py`, `frontend/src/contracts.ts`)
  plus an asset loader and manifest. Goal: one version, the integration's own.
- **The Studio websocket accepts consent fields and ignores them** (`route`, `authority`).

## Models

- **The golden fixtures use the opaque labels** `modern` and `pending` (`tests/contract/fixtures`,
  `tools/rebuild_baseline/baseline.json` "revisions"); the tests map each label to an identity.
- **The older H617A scene conversion is in shared code behind a flag** (`if geometry.v0` in
  `protocol/writers/effect_bodies.py`). Formats should be named inputs; conversions should be named after the format.
- **H618A read-back layouts are unqualified**, except four per page on 3/1 with hardware 3.08.01, which was
  observed on a real lamp. The colour-only page (0xa2) and three per page are unobserved, and
  H618A's scene-mode reply is assumed to match the H617A's zero padding.
- **No lamp yet tests a protocol ID query**: identity takes the protocol ID from advertisements only.
- **The early command language (H6199 on protocol 1/1) has no device evidence.** Its brightness register, colour and
  music selectors, A1 uploads and their acknowledgement, and its colour-only pages match the baseline byte for
  byte, but the baseline came from speculative schemas never confirmed on hardware. The `0xfe` before each
  A1 palette DIY body is kept as an unexplained constant.
- **Scenes that share a selector are told apart only by what was asked.** On the early language every uploaded scene
  of a type runs through one selector, so the mode reply cannot say which. The light shows the scene it last asked
  for; after a restart, or when the lamp was changed elsewhere, it shows no effect and the scene code.
- **H6199 is missing DreamView** (contract §3, §4 and §5): its services, storage and entry handover.
- **Camera controls are offered on one identity only; the reference offers them on every H6199.** The strip direction,
  camera position and gradient registers and the camera status are tested on one identity. The reference has no
  version check for them. Absent and incompatible camera states have never been seen. Other identities keep the
  entities' registry rows but get no entities. Decision pending.
- **The Wi-Fi chip's versions are not part of identity, but the reference decides four video settings by them.**
  White balance, edge brightness, blank screen and whole-strip video brightness are offered there by firmware,
  hardware and the Wi-Fi chip's versions together; here by firmware, hardware and protocol ID alone, so these settings
  may reach a lamp the reference would not send them to. A lamp can say so itself: an H6199 on firmware 1.10.04,
  hardware 3.02.01 answers the edge-brightness read with zeros (no edges) although the rules grant it edge brightness,
  and answers white balance and blank screen in full. Whether an empty answer always means the setting is missing,
  and how white balance answers on a lamp without it, is unchecked. Decision pending.
- **Video settings read-back is tested on one lamp.** The mode reply's settings, white balance and blank screen
  decode on an H6199 with firmware 1.10.04 and hardware 3.02.01, which reports a video mode brightness of 0; a mode
  write there kept the lamp's own softness and brightness. A full edge-brightness reply has never been seen. White
  balance the lamp sets itself, or gains off the model's scale, have no position and show as unknown.
- **Routine reads are much heavier than the reference's.** Every 5 s the integration reads power, brightness, mode and
  every segment page (about seven frames on these models). The reference checks power alone every 2 s and reads
  everything again when power changed outside it, so changes that leave power alone go unseen there. Affects every
  model. Decision pending.
- **Whole-strip video brightness is not offered.** H6199 lamps without edge brightness take one brightness for the
  whole strip in video mode.
- **The white-balance reply's reset gains are unused.** The reply carries the gains a reset restores, then the gains in
  use; only the second is read, and no reset is offered.
- A profile asking for sound effects off is not refused on a lamp without them: off is what such a lamp does.

## Research

- **Some models are told which protocol the controlling side supports after a firmware update**, so their protocol
  ID can change. None of the first three models is among them; check when migrating the others.

## Skills

- **The add, audit and fix skills must define what supporting a model means:** every protocol ID the reference lists,
  every identity-dependent rule (firmware, hardware, chip, protocol ID) and the evidence for each. An unlisted
  protocol ID in the field is a miss to fix, not a normal case.

## Layers

- **Layer rules are not enforced**; import-linter is planned.

## Docs and tooling

- **README.md is out of date.** It must be rewritten before merge.
- **CONTRIBUTING.md's Architecture section and the Govee skills are out of date** (each carries a banner saying so;
  AGENTS.md points design questions at the design docs). Both are rewritten at lock-in.
- **There is no scene catalogue refresh tool.**
