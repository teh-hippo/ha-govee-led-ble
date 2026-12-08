# Known problems

Areas we know are wrong or unclear, kept so nothing is forgotten. Each entry says where it is and why it is wrong.
Remove an entry when it is fixed; do not mark it done.

## Migration from master (deferred; no model carries any of it)

- **Effect names:** master's scene aliases (`Scene: X`, `X [Scene]`, `Built-in` forms), legacy music slugs and the
  reserved names; automations call these (contract §2, effect label algorithm).
- **Scene names from other catalogues:** H617E users know some scenes by H617A's names.
- **Saved Studio items** made for another model, and stored effect names that collide with built-ins.

## Studio (reworked once the first three models are in and the model structure is settled)

- **Effect rules exist twice:** `effects/content.py` and `frontend/src/validation.ts`. The integration must own them alone.
- **The panel packs layer flags with bit masks** (`frontend/src/advanced-effect-model.ts`), duplicating the schema's
  bit fields; the Studio document format should carry the fields by name.
- **The panel knows about specific models:** SKU names in six frontend files, per-model editors (H60B0, H7025,
  projector) and `native-effect-policies.ts`; the H60B0 editor has its segment count (8) written in. The integration
  should describe the model; the panel should have screens per feature, never per model (architecture §6.1).
- **Studio's facts are per model, not per device:** `studio.json` repeats what the mapping says; Studio narrows
  them to what the lamp's identity takes before the panel sees them.
- **The panel re-checks everything the integration sends:** about 2,900 lines of TypeScript decoders.
- **Nothing proves the panel and the integration agree:** the frontend test data comes from a script that builds what
  it thinks the integration sends (`tools/generate_frontend_contract_fixtures.py`, which imports modules that no
  longer exist, so `make check` and CI fail). It is not kept in git and covers a different set of models. A second,
  separate check (`tests/contract/test_studio.py`) compares against a fixed snapshot.
- **Version machinery:** four version numbers kept in step by hand (`studio/contracts.py`, `frontend/src/contracts.ts`)
  plus an asset loader and manifest. Goal: one version, the integration's own.
- **Studio's catalogue has an H617A at its top** (`LEGACY_CATALOGUE_SKU`), because the panel reads it there and for
  saved items without a model; generic DIY items take the first model that runs them. Which lamp runs an item is
  decided per light by its compatibility, so nothing runs on the wrong lamp.
- **Six commands the panel offers answer "unavailable"** (`studio/websocket.py`: scene detail, apply, reset and
  default, scene Live and music edits), and Live saves only template defaults: the scene browser and scene default
  editing do not work yet.
- **Cancel cannot put back everything a lamp reports as unknown.** A white balance the lamp chose itself has no
  position to write, so a preview's white balance stays; a scene starts again at its default speed and music at the
  model's default sensitivity, which the lamp does not report. The panel shows only a failed Cancel, so `restored_static` goes unseen.
- **Preview health is a fixed "healthy"**; the panel decodes it and never shows it. Drop it or make it real.
- **A DIY destination consent's `authority` is never checked:** the integration grants none, so the panel never
  builds a consent; one sent anyway must name this light, its model's route and its range.

## Models

- **H60A6 without a protocol ID has one qualified colour identity.** Firmware 1.00.41 on hardware 1.04.03 gets
  thirteen sections, matching master's byte records and the owner-qualified identity. Other version pairs without an
  ID keep scenes, native effects, the panel/ring switches and power-on behaviour (the reference offers those to the
  product type), but no colour. This exact-pair qualification is a deliberate deviation from the protocol-ID checks, not a version range.
  With no colour to write back, effect off there is refused: it cannot leave a scene. What those lamps should really
  take is decided at the H60A6 audit.
- **H60A6's recorded unlisted 2/1 identity differs from master.** The rebuild treats it as the newest listed ID, 1/3,
  as the architecture requires, granting sections and settings that master withheld. The baseline names every
  affected request as a known disagreement; protocol-ID-only records still wait for firmware and hardware.
- **H60A6 native uploads have no new hardware qualification.** Their layer fields, A4 framing and acknowledgement
  are qualified by the message definitions and checked against the byte records. Rendering, timing and negative
  upload verdicts are covered by a fake lamp only. The migration retains the existing Supported status.

- **The byte baseline keeps its recorded labels** (`tools/rebuild_baseline/baseline.json` "revisions": `legacy`,
  `modern`, `pact…`); `tests/models/test_baseline.py` maps each to an identity from its recorded context.
- **H618A read-back layouts are unqualified**, except four per page on 3/1 with hardware 3.08.01, which was
  observed on a real lamp although the reference reads every H618A three per page. Three per page is unobserved, and
  H618A's scene-mode reply is assumed to match the H617A's zero padding.
- **Authored layered effects are fitted to the installed light count**, unchecked against the reference: its
  catalogue scenes are sent as the catalogue gives them, but the path for effects authored in its editor is not yet
  traced.
- **H617E music presets follow the reference's own defaults at 30 lights, not master (decided 2026-12-07):** piano keys
  9 keys, keys off 1 to 10; hopping on no background colour at brightness 25; fountain from both ends, pieces 2 long,
  3 of them; separation at point 3, gradient off, speed 99, on the standard palette. Day and night already matched.
  The H617A still sends master's presets, which differ from the reference the same way.
- **No lamp yet tests a protocol ID query**: identity takes the protocol ID from advertisements only.
- **The early command language (H6199 on protocol 1/1) has no device evidence.** Its brightness register, colour and
  music selectors, A1 uploads and their acknowledgement, and its colour-only pages match the baseline byte for
  byte, but the baseline came from speculative schemas never confirmed on hardware. The `0xfe` before each
  A1 palette DIY body is kept as an unexplained constant. Not a template for any other model.
- **Scenes that share a selector are told apart only by what was asked.** On the early language every uploaded scene
  of a type runs through one selector, so the mode reply cannot say which. The light shows the scene it last asked
  for; after a restart, or when the lamp was changed elsewhere, it shows no effect and the scene code.
- **DreamView leaves groups and members to the user** (a decision, contract §5). Its settings, switch and member
  connections are read and written; building, clearing and deleting a group are not, because groups are made in
  the reference and cannot be rebuilt here: a member needs a command version only its cloud supplies. Users
  remove member lamps from Home Assistant.
  Tested on one H6199 (firmware 1.10.04, hardware 3.02.01) with one H617A member. A member's slot reads 0 when
  disconnected by command, 1 when wanted but not connected, 2 while driven. A lamp takes one connection, so whoever
  connects first keeps the member: Home Assistant holding it leaves DreamView running without it, and the H6199
  takes it within seconds of release. Disconnecting one member returns it to Home Assistant while DreamView runs.
- **An H6199 starts an upload without waiting for its acknowledgement.** Earlier code never waited on this model,
  so a refused upload starts what the slot already held. Whether the lamp acknowledges every upload is untested.
- **Camera controls are tested on one identity.** Every H6199 whose command language is known gets them, as the
  reference offers them; only firmware 1.10.04 on hardware 3.02.01 has been tried. Absent and incompatible camera
  states have never been seen. A deliberate deviation from master, which offered them on one qualified identity;
  not a template for any other model.
- **Video settings read-back is tested on one lamp.** The mode reply's settings, white balance, blank screen and edges
  decode on an H6199 with firmware 1.10.04 and hardware 3.02.01, which reports a video mode brightness of 0; a mode
  write there kept the lamp's own softness and brightness. A lamp reports them only while a video mode runs, so a
  mode write uses what it last reported, kept across restarts, and otherwise the reference's values. White
  balance the lamp sets itself, or gains off the model's scale, have no position and show as unknown.
- **What a lamp reports unasked is untested.** The brightness report and the H6199's power report come from the
  reference alone. Power is the lowest bit of the light-status detail, as the reference reads it, and other lamps'
  captures show the same frame start (`ee 30 01`). An H6199 (firmware 1.10.04) sent neither when the integration
  changed power and brightness; changes made at the lamp or by its remote are untried.
- **Whole-strip video brightness is not offered.** H6199 lamps without edge brightness take one brightness for the
  whole strip in video mode.
- **The white-balance reply's reset gains are unused.** The reply carries the gains a reset restores, then the gains in
  use; only the second is read, and no reset is offered.
- A profile asking for sound effects off is not refused on a lamp without them: off is what such a lamp does.
- **A protocol ID query is not yet read.** `runtime/identity.py` and `coordinator.py` should refuse a query reply that
  disagrees with the advertisement; this comes with the first model that declares one.
- **The advertisement's encryption flag (bit 6 of the first byte) is not yet read** in `protocol/blocks/advertisement.ksy`;
  this comes with the first model whose rules use it.

## Research

- **Some models are told which protocol the controlling side supports after a firmware update**, so their protocol
  ID can change. None of the first three models is among them; check when migrating the others.

## Skills

- **The add, audit and fix skills must define what supporting a model means:** every protocol ID the reference lists,
  every identity-dependent rule (firmware, hardware, chip, protocol ID) and the evidence for each. An unlisted
  protocol ID in the field is a miss to fix, not a normal case.

## Docs and tooling

- **The Govee skills are out of date** (each carries a banner saying so). They are rewritten at lock-in.
- **The test suite does not yet meet the [test rules](../../CONTRIBUTING.md#tests).** Per-model test files and SKU names
  outside `tests/models/` remain, the fake lamp has a default lamp, and there is no all-models smoke test or structure
  check. They are rewritten feature by feature, and the structure check's allow-list shrinks to nothing.
- **There is no scene catalogue refresh tool.**
