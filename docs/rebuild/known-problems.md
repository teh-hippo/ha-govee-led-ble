# Known problems

Areas we know are wrong or unclear, kept so nothing is forgotten. Each entry says where it is and why it is wrong.
Remove an entry when it is fixed; do not mark it done.

Migration from master is deferred and no model carries any of it: see [migration](../migration.md).

## Studio

- **Cancel cannot put back everything a lamp reports as unknown.** A white balance the lamp chose itself has no
  position to write, so a preview's white balance stays; a scene starts again at its default speed and music at the
  model's default sensitivity, which the lamp does not report.
- **Ceiling point-group and multi-part authoring have no Studio screen yet:** H60A6 keeps its scene catalogue in Studio and its native effect definitions in Python, while its point-group DIY and paint screens wait for the multi-part Studio surface.

## Models

- **H60A1 without a protocol ID has one qualified colour identity, write-only panel brightness, and no segment
  brightness.** Firmware 1.02.20 on hardware 1.04.03 gets fourteen sections, matching master's byte records and
  owner sessions; other version pairs without an ID keep power, brightness, scenes and palette effects only.
  Panel brightness is write-only (`ACK`), and per-segment brightness is withheld because owner sessions showed
  acknowledgement without visible dimming.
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
- **H6020 custom music modes (`0x13` codes `56..79`) and matrix graffiti DIY authoring are not built yet:** H6020
  exposes power, brightness, static colour and Kelvin, six segments, gradual control and its 107 stock scenes, while
  its custom `0x41` music body layouts and matrix graffiti DIY wait for their family codecs (`H6020` / `H6022` /
  `H6079`).

- **The byte baseline keeps its recorded labels** (`tools/rebuild_baseline/baseline.json` "revisions": `legacy`,
  `modern`, `pact…`); `tests/models/test_baseline.py` maps each to an identity from its recorded context.
- **H618A read-back layouts are unqualified**, except four per page on 3/1 with hardware 3.08.01, which was
  observed on a real lamp although the reference reads every H618A three per page. Three per page is unobserved.
- **H618A format-1 scenes on protocol 3/1 hardware 3.x deviate from the reference's firmware threshold.** The reference
  checks firmware at least 1.06.00 and hardware at least 1.00.02 across chip families; a real H618A on protocol 3/1
  with hardware 3.08.01 and firmware 1.00.11 accepted and reported format-1 scenes (codes 2184 and 10005), so protocol
  3/1 on hardware 3.00.00 or later gets format 1 regardless of firmware number.
- **No lamp yet tests a protocol ID query**: identity takes the protocol ID from advertisements only, and a query reply that disagrees with the advertisement is not yet refused.
- **The early command language (H6199 on protocol 1/1) has no device evidence.** Its brightness register, colour and
  music selectors, A1 uploads and their acknowledgement, and its colour-only pages match the baseline byte for
  byte, but the baseline came from speculative schemas never confirmed on hardware. The `0xfe` before each
  A1 palette DIY body is kept as an unexplained constant. Not a template for any other model.
- **Scenes that share a selector are told apart only by what was asked.** On the early language every uploaded scene
  of a type runs through one selector, so the mode reply cannot say which. The light shows the scene it last asked
  for; after a restart, or when the lamp was changed elsewhere, it shows no effect and the scene code.
- **DreamView leaves groups and members to the user** (a decision). Its settings, switch and member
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
- A request for sound effects off is not refused on a lamp without them: off is what such a lamp does.

## Docs and tooling

- **There is no scene catalogue refresh tool.**
- **Identity inputs and conditions beyond the advertisement and version queries are not built:** the encryption
  handshake's identity and format-2 marker's protocol ID, the Bluetooth name, a user-configured value, protocol type
  or code ranges, firmware and hardware in the same family, and "known or unknown" conditions.
- **v1 session encryption and factory-encryption SKU seeding are not built** (`H60B2`, `H61F5` and `H70C2` need `v1`
  when migrated).
- **A model master never shipped fails `test_every_model_has_a_baseline`** in `tests/models/test_baseline.py` until the
  baseline is deleted.
- **Pushes to `rebuild` get no CI:** `validate.yml` runs only for `master`.
