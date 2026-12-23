# Known problems

What is missing, where we deliberately differ from the reference, and what has not been tested on hardware.
Remove a defect or gap when it is fixed. Keep decisions and test limits until the evidence changes.

For existing installations, see [upgrade gaps](compatibility.md#open-upgrade-gaps).

## Release holds

- **#973: mode replies and recovery.** Hold candidates containing this change until
  [independent review](evidence.md#independent-review) and [regression comparisons](evidence.md#check-for-regressions)
  cover every affected identity and shared path, including added and removed static confirmation, music recognition,
  signed colour handling and restoration.  Require evidence for any exclusion and resolve unexplained differences.
  The behaviours below describe the integration, not verification of the changes in #973.

## Bluetooth encryption limits

The lamp determines the wire format.  Changing the cipher in Home Assistant alone would prevent communication.

- **V1** uses AES-ECB for complete blocks and RC4 for the remainder.  Messages are not authenticated.
  Do not rely on this protocol to protect sensitive data or verify who sent a command.
- **V2** uses a single AES-ECB block for key derivation, not for payload encryption.
  Payloads use AES-GCM.  The simulated lamp independently implements the same derivation for tests.

## Unbuilt features and known defects

- **H6093 projector (#623).** The explicit initialisation action ([tests](../tests/models/test_projector.py))
  replaces the appearance; it does not restore a previous one.  Only protocol 1/1 supplies the live
  appearance needed for direct star and aurora edits.  Studio Projection instead authors a complete
  saved effect; it does not read or replace the initial appearance as a prerequisite.
  The reference has no native Kelvin control.  Catalogue speed changes follow its second star speed
  assignment to flicker, not movement.  Physical behaviour remains unverified.

- **H8604 enclosure lighting.** HDMI input selection does not control the sync box's own light.
  The separate `33 B6` command takes enabled, brightness (1–100), inverted automatic mode and a selection.
  The corresponding state occupies payload bytes 3–6 of `AA 07 08`, with byte 5 zero for true.
  Studio exposes this setting separately in video profiles.  Existing video templates do not reset the
  input, sensitivity or calibration when switching mode.  The HDMI routes are untested on hardware.

- **H1A42, H1A43 and H1AB2 read installed length but cannot recalibrate it.** Both `33 5A` operations take a count
  of one followed by the selected nominal length in ICs (big-endian 16-bit).
  H1A42 accepts 1–3 whole metres and H1A43 accepts 1–5, both at 4 ICs per metre.
  H1AB2 accepts 1–5 whole metres at 10 ICs per metre.  Each defaults to its maximum length.
  Restore (5) finishes directly.  Cut (6) needs start (0), locate (1, source zero and the
  one-based final IC), then confirm (4) or cancel (3).  The single installed-count control cannot distinguish
  restoring 3 m from locating the 3 m mark on a cut 5 m strip.  The original length and the user's visual confirmation
  of the final IC cannot be inferred from the installed count read by `AA 40`.

- **H705F blending is untested on hardware.** The **Gradual** switch follows the reference's register, read and write.
- **A zero or negative installed-light count is untested.** No owner has reported one.  A lamp that answers the
  `AA 40` query with either uses its model's normal count, so segment controls may not match the strip.
- **H7025 hardware identification and effect editing.** Firmware 1.03.13 reportedly did not answer the hardware
  query in [#148](https://github.com/teh-hippo/ha-govee-led-ble/issues/148#issuecomment-7026577595).
  Setup continues without it, so the hardware version stays unknown.  The bulb palette editor uses preset defaults
  for some extra parameters, including spray spacing and streamer direction.  Saved native effects retain
  these values during playback, but their original documents are not editable in Studio.
  Segment readback and recovery after an interrupted upload remain unverified on hardware.

- **H61F5 reads the installed strip length but cannot recalibrate it.** The reference first selects a length
  of 2–10 whole metres (10 lights per metre).  `33 46` action 5 restores the selected length; action 6
  selects the original length of a cut strip.  Both take channel zero and a big-endian 16-bit light count.
  Only action 6 leads to start (0), location (1, channel zero, one-based last light up to the original
  count), then confirm (4) or cancel (3).  A single installed count cannot identify the original length
  or whether the strip was cut.  The reference proceeds from length selection without checking success;
  whether cancellation restores the previous length is unknown.  Segment controls follow `AA 40`,
  rounded up in groups of five.  Counts up to 100 lights (10 m, 20 segments) are accepted; a larger reported count is treated as 100.
- **H61F5 lamp presets are not available in Home Assistant.** The reference's connected settings screen
  manages up to six ordered presets on the lamp.  It reads `AC 04` multipart records for colours, scenes
  and segment colours, adds and reorders via `A3` subtype `0B` operations 3 and 4, and deletes via `33 7C`
  using a type-specific identifier.  These operations require an inventory reader and editor.  Neither
  the 166 catalogue entries nor effects saved in Home Assistant describe the lamp's current presets.

- **H1771 source mapping.** The header and colour preview agree on which source controls each position, but
  the artwork reverses the labels.  The physical layout, mixed colour recovery and rendering of both DIY
  sections need owner confirmation.
- **H60B0 source intent and DIY.** Matching fresh colours restore the confirmed RGB or Kelvin choice per
  position.  Without that saved choice, a shared Kelvin hint cannot tell RGB white from a temperature.
  The combined connection read requests `41 A5 42 2C`.  Packed `42` reports switches, ripple speed and bottom white settings,
  not the top segment brightness.  That brightness comes from the final `A5` page.  The `2C` record remains opaque.
  Studio edits whole and side fades on protocol 1/1 and 1/2, and top and side fades on 1/3.
  Choose a single-layer template, two to eight colours and speed 1–100.  Combined templates have no editor.
  Combined templates use scene 510.
  Family 8, advanced ripple and protocol 1/3 bottom colour-temperature layers remain unsupported.
  Physical ripple speed and bottom illumination during combined scenes remain unverified.
- **An effect name alone does not establish its settings.** Scene speed or music settings may be unknown.
  H6139's single-mode music reply does report writable sensitivity and colour.
  On original H6138, H6139, H613B through H613E and H6159 controllers from firmware 1.07.00,
  the reference reads sensitivity but not colour for Dynamic and Soft.
  Earlier styled replies and the later advertised controllers report both settings.
  On H6138, H6139, H613B through H613E, H6179 and H6181 (10/1 or 10/2), and H6159 and H6182 (2/1),
  controllers without Bloom and Shiny acknowledge a Dynamic or Soft selection separately from the style they report.
  A later report can change the displayed selection without changing the saved effect.
  These differences have not been verified on physical strips.
  Multi-colour strips with ambiguous colour positions cannot restore externally started music from the name alone.
  White balance cannot be restored from gains with no writable position.
- **External music on floor lamps.** On H6072, H6076 and H60B2, an external music report indicates music
  but cannot name, resume or confirm an onboard preset, even if the numbers match.
- **Earlier static modes on shared pages.** H612A, H6144, H617A, H617C, H617E, H617F, H618A, H619A, H6006, H6008, H600A,
  H600B and H601C read colour for `02`, `0B`, `0D` and `15`.  `14` selects static mode without a new colour.
  On these strips a positive whole-strip temperature supplies colour, while section replies supply levels.
  These earlier layouts have not been verified across all listed devices.  For H6072 and H6076 both `14` and `15` carry colour settings.
  We accept both `0D` and `15` for H60A1, but only `0D` for H70B1.
  We do not treat `0D` as confirmation of a static colour for H1A42, H1A43, H1AB2, H605C, H6072, H6076,
  H607C, H61E5, H61F5, H705A, H705F or H70C2.  An unrecognised mode leaves the mode unknown and can raise an unexpected-message notice.
- **Historical replies.** H6022 reported `15` under an older integration (#622), but the reference uses `0D`.
  H6127 `03` and `07` have no established active onboard route.  These replies leave the mode unknown and
  can trigger an unexpected-message notice if repeated on separate connections.
- **Ceiling multi-part authoring has no Studio screen.** H60A6 supports Spatial and single-layer Paint in Studio.
  Position 1 is the centre; the five rings start at positions 2, 14, 38, 74 and 122, from inside to outside.
  Multi-layer Paint and point-group DIY still require native content.
- **H70B1 supports a single curtain.** Studio drawings use a 20×26 grid with up to five layers or frames.
  Detailed drawings can exceed the 97-frame upload limit.  Reduce the number of colours or layers.
  Bluetooth identifies panels during setup, but joining and separating them requires a network service.
  Control of already joined panels and physical playback have not been verified.
- **Matrix drawing and projector effects have no hardware qualification.** H6020 draws on a 21×11 grid,
  not its six control segments. H6022 uses a 12×11 grid and up to three layers. These drawings are not
  interchangeable. Studio previews frame order and timing, not device motion effects. File import is not provided.
- **H6020 custom music is unavailable.** The reference offers codes `56`, `57` and `64..77` below
  firmware `1.00.25`. From `1.00.25`, it replaces `56` with `78` and adds `79`. Applying a custom effect
  needs a `0x41` upload before the `0x13` selector. The selector alone can adjust sensitivity but cannot
  supply the custom effect.
- **Out-of-range reports are not seen on a lamp (#960).** Effect Off omits section levels past 100 on H6046, H6053 and H6144.
  How a lamp handles out-of-range levels sent back unchanged remains unverified.
- **The white-balance reply's reset gains are unused.** The reply carries the reset gains and the gains in use.
  Only the second is read, and no reset is offered.
- **No general protocol ID query fallback.** Identity normally uses advertisements, with an existing entry's
  configured protocol ID as a fallback on H6102. H6195 requires a query reply and does not compare it against
  the advertisement.  The reference uses percentage brightness and music selector `13` for an advertised
  2/1 controller.  We cannot establish that a 2/1 query reply alone means the same thing.
  The integration still uses the 6–254 brightness register and selector `0E` for both cases.
  On H6102, H6125 and H6127 below firmware 1.03.01 and H6117 below hardware 1.00.02,
  the locally observed ID alone may not distinguish every controller the reference can reopen.
- **Additional identity inputs and rule conditions are not built:** identity from the encryption handshake or
  format-2 protocol ID marker, Bluetooth-name rule conditions, configured values outside H6102, protocol type or code
  ranges, same-family firmware and hardware, and tests for whether a value is known.
  `IdentityPolicy.protocol_id_names` already filters which names may supply an advertised protocol ID.
- **The encryption flag comes from advertisements and markers only.** The reference also sets it from the cloud
  and a server SKU list, and keeps it across restarts. We keep it only in memory, so a lamp that advertises no
  flag and declares no version 1 or 2 marker connects as plaintext until it advertises the flag again.
- **H7020 and H7029 use the bundled stock-scene bodies unchanged at every string count.** The earlier integration fitted
  some layered scenes to the installed geometry or refused them without a measured layout. The reference sends the
  prepared body unchanged; count-specific catalogue variants and scene sound options remain unverified.
  H7029's four-layer Spin ignores the fifth speed page inherited from the longer catalogue body.
  Mixed 8+15 bulb readback and Spin playback remain unverified on hardware.
- **H60B2 effect recovery.** If Home Assistant starts during an effect, `effect: off` uses the colours and levels
  the lamp reports for its three heads.  Without the original white temperature, it restores the tint as RGB.
  In static mode a reported whole-lamp temperature supplies the colour for all three heads.
  A subsequent head report updates the levels.  Conflicting head colours have not been observed on hardware.
  [Owner observations](https://github.com/teh-hippo/ha-govee-led-ble/issues/790#issuecomment-7345707727) show the same
  static colour on all heads during five music effects.  Different colours and levels per head, Hopping, Rolling,
  scenes and DIY effects still need hardware confirmation.
- **H6020 native scenes.** The generator validates the raster envelope and removes its `50` marker before upload.
  Waterfall and Goldfish use the existing native route despite their catalogue version 1.
- **H6076, H61E5 and H617A scene speeds.** Omit options whose default would change the embedded upload
  (for example H61E5 Sports).  H617A Glacier retains its established default rewrite.

## Deliberate deviations and scope decisions

- **H60B2 hardware query.** Silence counts towards the normal unanswered-read limit so HA can retry setup.
  An empty reply still completes the read without replacing a known hardware version.
- **Encrypted V2 transport.** Small writes use the fragmented 12-byte-tag format. We do not send a fragmented
  16-byte-tag request: the reference changes the fragment count after authenticating it. The fragmented path
  has software vectors but no physical confirmation.

- **H6159 and H6182 discovery.** Only an observed original name or a `GBK_` name with a protocol ID selects a controller.
  Original controllers require hardware but not firmware.  H6159 retries unknown firmware once after reading hardware.
  Without a known version, firmware-gated features stay off until a later connection supplies it.
  An H6159 owner confirmed colour, white and brightness on one strip.  Restoration remains unverified on hardware.
- **H1A42 scenes.** The catalogue offers Illumination and White Light (42 and 43), but the lamp refuses them
  (issue #769).  Its catalogue excludes both.
- **H6179 scenes.** The original controller runs only the seven built-in codes.  The advertised 10/1 and 10/2
  controllers take the whole download; both show code 8 as Blinking, where the download says Twinkle.

- **H6181 original colour.** Controllers without a qualifying advertised ID take `33 05 02`; the later ones take
  `33 05 0D`.  [An owner confirmed `02`](https://github.com/teh-hippo/ha-govee-led-ble/issues/580#issuecomment-6828539836)
  on hardware 1.00.03 with firmware 1.03.00.
  A [flagged white report](https://github.com/teh-hippo/ha-govee-led-ble/issues/580#issuecomment-6902383311)
  with a zero companion identifies white without a temperature.  It cannot confirm RGB or restore an exact colour.
  The visible white tone and recovery after switching off and on remain unconfirmed.

- **H60A1 without a protocol ID has one qualified colour identity, write-only panel brightness, and no segment
  brightness.** Firmware 1.02.20 on hardware 1.04.03 gets fourteen sections, matching
  owner sessions; other version pairs without an ID keep power, brightness, scenes and palette effects only.
  Panel brightness is write-only (`ACK`), and per-segment brightness is withheld because owner sessions showed
  acknowledgement without visible dimming.
- **H60A6 without a protocol ID has one qualified colour identity.** Firmware 1.00.41 on hardware 1.04.03 gets
  thirteen sections, matching the owner-qualified identity. Other version pairs without an
  ID keep scenes, native effects, the panel/ring switches and power-on behaviour (the reference offers those to the
  product type), but no colour. This exact-pair qualification is a deliberate deviation from the protocol-ID checks, not a version range.
  With no colour to write back, effect off there is refused: it cannot leave a scene. What those lamps should really
  take is not traced.
- **H618A format-1 scenes on protocol 3/1 hardware 3.x deviate from the reference's firmware threshold.** The reference
  checks firmware at least 1.06.00 and hardware at least 1.00.02 across chip families; a real H618A on protocol 3/1
  with hardware 3.08.01 and firmware 1.00.11 accepted and reported format-1 scenes (codes 2184 and 10005), so protocol
  3/1 on hardware 3.00.00 or later gets format 1 regardless of firmware number.
- **DreamView uses existing groups.** Home Assistant can change settings, switch DreamView on or off, and connect
  or disconnect existing members. It cannot build, clear or delete a group: adding a member needs a command version
  only the cloud supplies. Remove member lamps from Home Assistant to avoid competing for their connections.
  H66A0 reports ten raw connection slots but not a member roster or effective capacity. Its individual member
  brightness and connection writes are unavailable, even after reading the slots; group brightness remains usable.
- **Turning sound effects off is accepted on a lamp without that feature.** Off is already its behaviour.
- **An answer still missing when the next request of its kind has waited its own wait is taken as lost.** That
  request then goes ahead; if the lost answer still arrived, it would be taken as that request's answer and evidence.
  Notifications on a live link arrive in order, so this needs an answer delayed past both waits without the link ending.
- **An upload's acknowledgement gets one write's wait after its last packet.** The reference gives the whole
  upload 3 s for every four packets, at least 3 s; a large upload acknowledged later than 6 s fails here.
- **A version 1 handshake step is not retried within a connection.** The reference retries a step up to three
  times, 300 ms apart; we fail the connection and rely on reconnecting.

## Hardware evidence and limits

- **H6008 has not been exercised on a physical bulb.** Local discovery, dimming, colour, tunable white, scenes and
  custom palettes still need owner confirmation.  The protocol ID for the [reported firmware and hardware](https://github.com/teh-hippo/ha-govee-led-ble/issues/956) is unknown.
  The integration recognises a `13` music reply but cannot start music on this bulb.
- **H7020, H7029 and H705A:** whole-light and partial Kelvin writes use white direct RGB and a separate tint.
  The effect of the corrected direct colour on physical rendering is unverified.
- **H61E5:** whole-strip Kelvin uses black direct RGB and a separate tint.  Physical rendering is unverified.
  For individual segments use RGB, not a Kelvin command.

- **H605C independent zone read.** [One H605C controller](https://github.com/teh-hippo/ha-govee-led-ble/issues/897)
  (protocol 1/1, BLE firmware 1.01.00 and hardware 3.02.01, Wi-Fi firmware 1.00.18 and hardware 1.03.30)
  did not answer `AA AE 01` but reported all four zones in `AA 05`.
  The owner verified setup and Movie/Game switches on a patched RC.  Live was not tested on hardware.

- **H6195 hardware evidence covers one controller.** The [owner's strip](https://github.com/teh-hippo/ha-govee-led-ble/issues/855)
  (protocol 1/1, firmware 1.07.01, hardware 1.00.01) confirmed basic Bluetooth controls and reported `FF` at
  full brightness, which reads as 100% even though the reference slider writes at most `FE`.
  The strip allows one Bluetooth connection at a time.  Close the other connection if Home Assistant cannot connect.
  The warm endpoint, effects, power-on behaviour, reconnects in Home Assistant and other protocol IDs have no owner confirmation.

- **H6125 and H6127 protocol 10/3 before firmware 1.03.01.** Both support blending.
  H6127 still has a single colour section, keeps its original music selector and uses a 6–254 brightness register on 1.x hardware.
  Below this firmware threshold, the reference would retain an older registration if one existed.
  We found no pairing path that creates such a record for 10/3.  We have not confirmed this
  protocol and firmware combination on hardware or observed a control failure.
  If an affected light behaves differently, include the advertised name format, protocol, firmware
  and hardware versions in the report, without the address or device-specific suffix.

- **A3 upload timing is provisional.** H6102, H6117 and H6127 retain 120 ms between A3 frames and before
  activation, H6006 and H6008 use 130 ms and H6159 retains 300 ms.  H6008 uses the interval observed on H6006,
  not a measurement on H6008.  The minimum safe spacing by hardware and effect is unverified.
- **H6006 palette DIY and alternate protocol IDs are not hardware-qualified.** Built-in scenes were exercised
  on firmware 1.00.59, hardware 1.02.00.  Basic lighting was also reported on hardware 1.02.01.
  Neither report identifies the advertised protocol ID.  Custom Single and Multi palettes follow the reference.
- **Type-3 scene uploads have no hardware qualification.** Their body walk, framing and activation have structural
  tests only; rendering, acknowledgement and device-specific catalogue availability remain unverified.
- **H6046 and H6053 noncanonical bar flags have no device evidence.** The reference reads any flags other than `00`, `01`,
  `10` or `11` as both bars off; the integration does the same. Their physical meaning is unverified.
- **H6053 paired colour.** On older controllers a selected RGB colour can report a temperature outside the
  white slider's range.  Confirmation of those colours has been checked with simulated replies only.
- **H60A6, H7046 and H1771 native scenes are not hardware-qualified.** Their catalogue bodies start with a `50`
  marker, which the reference checks and never sends.  An H60A6 owner confirmed this for paint
  ([#862](https://github.com/teh-hippo/ha-govee-led-ble/issues/862)); the other native effects follow the reference.
  Rendering, timing and upload refusals have only fake-lamp coverage.
- **H7046 still looks are unconfirmed on a real light.** One- and three-colour bulb looks are sent as a drawing with
  speed 0.  The reference accepts that speed, but nobody has confirmed that the bulb holds still.
- **H618A segment reads have been tested on one layout.** A real 3/1 lamp on hardware 3.08.01 returned four
  segments per page, although the reference reads three per page on every H618A. Three per page is unobserved.
- **H6199 on protocol 1/1 has no device evidence.** Its brightness register, colour and music selectors, A1
  uploads and acknowledgement, and colour-only pages match the byte baseline, but the underlying layouts were
  never confirmed on hardware. The `0xfe` before each A1 palette DIY body is unexplained. Do not copy it to
  another model.
- **H6139 has no device evidence.** Its product type 0 register brightness, flagged `0x02` colour, single-mode
  `0x03` music (read back as its only mode), A1 Basic/Mixed palette uploads with a `0xfe` prefix, and product type 39
  `0x13` music follow the reference but were never confirmed on hardware. New Basic/Mixed effects start with the
  authored code (1 through 240), not the A1 prefix.
- **H613C, H613D and H613E have no hardware playback or readback confirmation.** The reported Bluetooth names were
  seen through a proxy. Discovery with the advertised ID, power, colour, brightness, scenes, music,
  Basic/Mixed palettes and reconnect still need testing on real strips.
- **Colour picker Kelvin writes.** The picker supplies its tint in both RGB fields on H6138, H6139, H613B, H613C,
  H613D, H613E and H6181 on 10/1 and 10/2, H6159 and H6182 on 2/1, and H6179 and H70B1 on their listed controllers.
  A separate illumination control can use a different direct colour.  The visible difference has not been tested on hardware.
- **DreamView member connections were tested on one H6199** (firmware 1.10.04, hardware 3.02.01) with one H617A
  member. The member reports 0 when disconnected by command, 1 when wanted but not connected, and 2 while driven.
  A lamp takes one connection, so Home Assistant in Hold mode can keep DreamView from taking the member.
  When Home Assistant released it, the H6199 took it within seconds. Disconnecting one member returned it to
  Home Assistant while DreamView kept running.
- **Camera controls are tested on one identity.** Every H6199 whose command language is known gets them, as the
  reference offers them; only firmware 1.10.04 on hardware 3.02.01 has been tried. Absent and incompatible camera
  states have never been seen. Not a template for any other model.
- **Video settings read-back is tested on one lamp.** The mode reply's settings, white balance, blank screen and brightness zones
  decode on an H6199 with firmware 1.10.04 and hardware 3.02.01, which reports a video mode brightness of 0; a mode
  write there kept the lamp's own softness and brightness. A lamp reports them only while a video mode runs, so a
  mode write uses what it last reported, kept across restarts, and otherwise the reference's values.
  White balance gains outside the model's scale show as unknown.
- **Inline four-zone video is untested on a lamp.** Partial writes require a complete current video reply; a complete
  explicit request can enter video from a fresh non-video reply. Both require matching read-back.
  Replies have no transaction ID. Another controller can change the lamp between the read and write; the integration's
  lock cannot prevent that protocol race.
- **Picture/capture video has no new hardware qualification.**
  Its six-byte selector and raw versus normalised capture policies have fake-lamp coverage only.
  Unknown picture or out-of-range softness prevents a partial write; only a complete explicit selection can
  replace unknown parameters.
  The fixed byte's meaning, physical defaults and persistence remain unknown.
- **What a lamp reports unasked is untested.** The brightness report and the H6199's power report come from the
  reference alone. Power is the lowest bit of the light-status detail, as the reference reads it, and other lamps'
  captures show the same frame start (`ee 30 01`). An H6199 (firmware 1.10.04) sent neither when the integration
  changed power and brightness; changes made at the lamp or by its remote are untried.
