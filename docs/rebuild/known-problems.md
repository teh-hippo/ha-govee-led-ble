# Known problems

What is missing, where we deliberately differ from the reference, and what has not been tested on hardware.
Remove a defect or gap when it is fixed. Keep decisions and test limits until the evidence changes.

Migration from master is deferred and no model carries any of it: see [migration](../migration.md).

## Unbuilt features and known defects

- **Live cannot restore values the lamp does not report in a writable form.** A preview can leave changed white
  balance when the original gains have no writable position. A scene's speed and music sensitivity are not
  reported, so restarting an effect uses its defaults rather than the unknown values.
- **Ceiling point-group and multi-part authoring have no Studio screen.** H60A6 has its scenes in Studio and its
  native effects defined in Python, but no editor for point-group DIY or Paint.
- **H6020 custom music modes (`0x13` codes `56..79`) and matrix graffiti DIY authoring are not built.** H6020
  exposes power, brightness, static colour and Kelvin, six segments, gradual control and its 107 stock scenes.
  Custom `0x41` music bodies and matrix graffiti DIY need shared codecs for H6020, H6022 and H6079.
- **Scenes that share a selector are told apart only by what was asked.** On the early H6199 command set, uploaded
  scenes of one type share a start code. The light shows the scene it last asked for. After restart or a change
  made elsewhere, it shows the code but no effect name.
- **Whole-strip video brightness is not offered.** H6199 lamps without per-zone brightness accept one brightness
  value for the whole strip in Video mode.
- **The white-balance reply's reset gains are unused.** The reply carries the reset gains and the gains in use.
  Only the second is read, and no reset is offered.
- **No protocol ID query is implemented.** Identity uses advertisements only. There is no check for a query reply
  that disagrees with the advertisement.
- **Additional identity inputs and rule conditions are not built:** identity from the encryption handshake or
  format-2 protocol ID marker, Bluetooth-name rule conditions, user-configured values, protocol type or code
  ranges, same-family firmware and hardware, and tests for whether a value is known.
  `Model.protocol_id_names` already filters which names may supply an advertised protocol ID.
- **Version 1 session encryption and factory-encryption SKU seeding are not built.** H60B2, H61F5 and H70C2 need
  version 1 when migrated.
- **There is no scene catalogue refresh tool.**
- **A model master never shipped fails `test_every_model_has_a_baseline`** in `tests/models/test_baseline.py`
  until the baseline is retired.
- **A push to `rebuild` does not start CI.** `validate.yml` runs automatically on pushes to `master` and PRs
  targeting it. It can also be started manually.

## Deliberate deviations and scope decisions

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
- **The byte baseline keeps its recorded labels** (`tools/rebuild_baseline/baseline.json` "revisions": `legacy`,
  `modern`, `pact…`); `tests/models/test_baseline.py` maps each to an identity from its recorded context.
- **H618A format-1 scenes on protocol 3/1 hardware 3.x deviate from the reference's firmware threshold.** The reference
  checks firmware at least 1.06.00 and hardware at least 1.00.02 across chip families; a real H618A on protocol 3/1
  with hardware 3.08.01 and firmware 1.00.11 accepted and reported format-1 scenes (codes 2184 and 10005), so protocol
  3/1 on hardware 3.00.00 or later gets format 1 regardless of firmware number.
- **DreamView uses existing groups.** Home Assistant can change settings, switch DreamView on or off, and connect
  or disconnect existing members. It cannot build, clear or delete a group: adding a member needs a command version
  only the cloud supplies. Remove member lamps from Home Assistant to avoid competing for their connections.
- **Turning sound effects off is accepted on a lamp without that feature.** Off is already its behaviour.

## Hardware evidence and limits

- **H60A6 native uploads have no new hardware qualification.** The message definitions and byte records cover
  their layer fields, A4 framing and acknowledgement. Rendering, timing and upload refusals have only fake-lamp
  coverage. The migration keeps the existing Supported status.
- **H618A segment reads have been tested on one layout.** A real 3/1 lamp on hardware 3.08.01 returned four
  segments per page, although the reference reads three per page on every H618A. Three per page is unobserved.
- **H6199 on protocol 1/1 has no device evidence.** Its brightness register, colour and music selectors, A1
  uploads and acknowledgement, and colour-only pages match the byte baseline, but the underlying layouts were
  never confirmed on hardware. The `0xfe` before each A1 palette DIY body is unexplained. Do not copy it to
  another model.
- **DreamView member connections were tested on one H6199** (firmware 1.10.04, hardware 3.02.01) with one H617A
  member. The member reports 0 when disconnected by command, 1 when wanted but not connected, and 2 while driven.
  A lamp takes one connection, so Home Assistant in Hold mode can keep DreamView from taking the member.
  When Home Assistant released it, the H6199 took it within seconds. Disconnecting one member returned it to
  Home Assistant while DreamView kept running.
- **Camera controls are tested on one identity.** Every H6199 whose command language is known gets them, as the
  reference offers them; only firmware 1.10.04 on hardware 3.02.01 has been tried. Absent and incompatible camera
  states have never been seen. A deliberate deviation from master, which offered them on one qualified identity;
  not a template for any other model.
- **Video settings read-back is tested on one lamp.** The mode reply's settings, white balance, blank screen and brightness zones
  decode on an H6199 with firmware 1.10.04 and hardware 3.02.01, which reports a video mode brightness of 0; a mode
  write there kept the lamp's own softness and brightness. A lamp reports them only while a video mode runs, so a
  mode write uses what it last reported, kept across restarts, and otherwise the reference's values.
  White balance gains outside the model's scale show as unknown.
- **What a lamp reports unasked is untested.** The brightness report and the H6199's power report come from the
  reference alone. Power is the lowest bit of the light-status detail, as the reference reads it, and other lamps'
  captures show the same frame start (`ee 30 01`). An H6199 (firmware 1.10.04) sent neither when the integration
  changed power and brightness; changes made at the lamp or by its remote are untried.
