# Model evidence

## Start here

Start with the failing user action, exact identity and observed outcome.  Use the
[four responsibilities](architecture.md#1-principles) to find the first difference:

| Symptom | First comparison |
|---|---|
| Unexpected bytes or decoded value | Reference message against the model's Kaitai layout, writer and decoded fields. |
| Missing or excessive capability | Reachable reference caller and version checks against the resolved model rules. |
| Valid frames but wrong result | Reference sequence against integration requests, replies, activation and state updates. |
| Service works but Studio fails | Compare the same inputs through the Studio contract and service before changing device logic. |

Follow the evidence across boundaries.  For example, if Studio offers an invalid value, check both the
editor contract and what the compiler accepts before deciding where to fix it.

Before comparing commands, trace whether the reference lets that identity reach the control at all.
Compare with the [shared identity policy](architecture.md#31-identity-and-rules) and the resolved model, not just its declaration.
Distinguish what the lamp reported, which rules ran and whether the result is a deliberate deviation.
Keep observed actions and replies separate from the reporter's explanation of them.

Use the local Git setting `govee.evidenceRoot` to locate the private guide.  Open its `README.md` locally without
printing the setting or including it in reports.  Follow its model index for the exact SKU, its fallback for a missing
brief, then the relevant operation guide.  Check version coverage.  Navigation notes are leads, not proof.
If the location is unset, inaccessible or ambiguous, request the guide from the operator.  Mark dependent claims
`unchecked`; do not substitute a similar model.  Keep reusable navigation updates private and only make them when authorised.

### Mode transitions

For each distinct layout, trace entry from another mode, switching, a partial edit, explicit recall and recovery.
First compare Kaitai with the reference's outgoing fields and incoming parser separately from selectable ranges.
Trace where each omitted value comes from, including first use and reconnect.  Exercise the public action at
capability boundaries and compare actual bytes, untouched settings and confirmation with the independent trace.
Include missing replies and refusals.  Reuse cases across identities; test model selection separately.

Record the identity, operation, expected result, observed result and limits of the evidence.  Separate declarations
from behaviour: metadata can identify a model without proving a command works.  Check whether a firmware update
can change the protocol ID.  Resolve conflicts for the same identity before generalising to other versions.

## Identity fundamentals

Settle these for every model before any rule.  Test one identity on each side of every split.

1. **Source.**  For every discovered name form, does the reference use, ignore or require the advertised pair?
   Check each prefix's separator and minimum length, and an advertisement without a pair.  Mirror the reference with
   `protocol_id_names`, `require_named_protocol_id` and `original_controller_names`.  If the lamp reports its pair
   only over BLE (as H6195 does), use `Read.PROTOCOL_ID` and test an absent reply.
2. **Admission.**  Find the handler that accepts each name and pair, and what it stores; parsing alone does not decide.
3. **List.**  List exactly the IDs the reference registers for the product type, including any type the SKU is
   remapped to.
4. **Routes.**  Name the route on each side of every check that sends a lamp elsewhere: protocol type or code
   threshold, name or version.  Each route has its own writes and reply layouts.
5. **Gaps.**  Test what an unlisted ID and an absent ID resolve to.  Replay carries no Bluetooth names and cannot
   grade 1 or 2.

Check siblings the reference handles the same way for existing fixes, and apply each correction to all of them.

## Scope a comparison

Start with existing evidence.  Reuse a [reachable path](#reference-code-that-counts) only for the same revision,
caller conditions, wire format, sequence and replies.  Compare a shared upload once, but check each distinct
activation separately.

Privately record each behaviour, identities, expected success and refusal, sources, outcome and remaining gaps.
Distinguish reference evidence, hardware observations, owner reports and software checks.  Count gaps, not permutations.

**Readback limits.** H617A (3.02.24, protocol 10/1) and H6199 (1.10.04, protocol 2/1) both reported
239, 240, then 239 for speed 50, 100, then 100.  Reconnect preserved the reused number and the previous
static segment colours.  Different layer counts also shared a scene code (503 and 403 respectively).
Neither read identifies rendered content, proves recall without upload or establishes survival across power loss.

## Triage historical replay

Group replay failures by controller and first differing operation.  Trace one representative failure per group
before changing expectations.  A wrong controller can change brightness, Kelvin limits and every effect route at
once.  Keep unregistered fallback identities separate from registered ones.

### Projector first use

For H6093 (type 271), distinguish an unavailable appearance from an empty one.
The reference requests the independent appearance extension on protocol 1/1, not 1/2 or 2/1.
All three request `AA 34`; receiving it does not authorise substituting a default palette.
Test an empty store and a restored store separately: neither connection, reconnect nor a partial edit
may initialise the projector.  A retained draft is not a current report.

Replay the historical `initialise_projector` configuration button separately from normal light control.
Only an explicit press authorises replacement.  Confirm the current protocol before writing power on,
master brightness 100%, then the native `A3 0C` appearance with blue aurora and stars at 50%,
movement and flicker disabled.  The historical pattern byte 4 means colour flow, not steady;
one blue colour hides the distinction.  Compare the single palette on 1/1 with both blue palettes
on 1/2 and 2/1.  Withhold the upload verdict or change connections before activation:
neither case may send `33 05 0C` or retry initialisation automatically.
Do not reuse this activation for catalogue scenes.
After activation, require fresh replies to `AA 34`, `AA 04` and `AA 05` showing projection on,
100% brightness and appearance mode `0C`.  Neither a selector acknowledgement nor cached matching
values confirm these observations.  Drop or contradict each reply independently and count the uploads:
an uncertain result must not repeat an appearance replacement.
For a source edit, change the other source on the lamp after setup, then change only the requested
source.  Use a new complete observation, preserve the sibling and any opaque extension, and compare
the whole returned appearance.  A missing observation must not fall back to a historical draft.
For playback, change tracks between setup and resume.  Check the fresh track, playing flag and
sound-enable flag in the same `AA 34` reply, independently of the projection flag.
After a valid selection, report track `00` or `FF`.  Neither pause nor resume may send `33 31`
with a cached or default track.  Bluetooth speaker mode blocks manual selection and resume, not pause.
Enabling local sound is a separate operation: send the setting followed by play for the first offered
track.  Disabling sends only the setting.

### Choosing regression cases

Use counterexamples that distinguish plausible implementations:

- Follow both branches of a feature check.  A false result can select a different editor rather than
  disable the feature.  A setting that skips its own read may use a reply fetched at connection time.
- Test confirmation through a complete apply, not just a decoded reply.  On H8604, effect `07` and
  voice `02` are invalid, not evidence for part-screen capture and sound off.  A successful write
  acknowledgement cannot repair that mismatch.  Conversely a valid four-channel calibration report
  can confirm a three-channel request: compare only the channels that identity writes.
- Distinguish a field in a video mode packet from a separately readable setting.
  For H8604 (type 243, 90 ICs, protocols 1/1, 2/1 and 3/1), compare Wi-Fi firmware
  2.02.10 and 2.02.11 at Wi-Fi hardware 2.01.10, 2.01.11 and 2.01.12.
  The HDMI controller adds the separate saturation read and offers red calibration and HDR calibration
  only at firmware 2.02.11 or later with hardware **exactly** 2.01.11.
  Check the version fields against their exported identities: the historical replay transposes these axes.
  The blank-screen and border-removal checks accept this product type independently.
  Do not drop the inline saturation byte from the video packet when the separate read is absent.
- Trace the notification listener separately from the query and the setting.  After H705A protocol 1/1
  acknowledges a recount, `AA 40` can still return the previous count.  A later `EE 21 00 48 06`
  supplies 72 physical lights, hence 18 colour sections, not six.  It must not satisfy a pending
  query.  Replay the same report on 1/2, where the listener is absent.
- Before changing a section count, trace the exact model's settings and colour controls.  Check whether
  installation can change the count.  Compare independent writes with readback pages: an accepted mask
  bit does not prove a separately readable section.  H70C2 selects ten sections (4 + 4 + 2), not the
  fifteen available on other strings.  Record conflicting hardware observations separately.
- Separate the installation action, reported light count and logical sections.  On H705A, a report of
  35 lights gives two complete strings of 12 but eight complete sections of four.  Reconstructing the
  light count from either loses information.  Test 36 as well: three strings and nine sections would
  mask both rounding errors.  Do not infer a string-count query from a string-count writer.
- Compare the catalogue body and its speed metadata separately.  H1A43 Fire retains the same body but
  default index 1 replaces the first layer's movement speed `FF` with `F7`.  Test at nominal length too:
  this difference does not come from fitting a scene to a shortened strip.
- Trace the editor choice separately through the catalogue lookup and the final upload.  On H1A43 and H1AB2,
  clockwise Paint maps direction 9 to effect ID 57, but the BLE body starts with `09` after subtype `03`.
  Paint addresses all physical positions, not just the logical sections (20 versus 15 on H1A43, 50 versus 10 on H1AB2).
- Trace the editor's own serialiser before applying Workshop conversions.  On a one-IC H1AB2 the Shine
  background keeps area `00`, not `A0`, and the foreground still selects `02 0A 05`.  Check each start:
  Shine and Meteor Shower start scene 2002 in the editor and scenes 505 and 504 on saved playback.
  Spin starts scene 508 in both workflows.  Blank Workshop layers start scene 402.
- Follow one editor action through the encoded body, upload subtype and activation.  On H6127 the count-first
  layered body starts scene 402, not 403.  A sharing command does not establish what the editor sends.
- Make the prefix and result bytes disagree.  H7025 accepts `A3 58 10 00` but rejects `A3 58 00 01`.
  Check the outgoing messages too: a rejected upload must not start playback.
- Test a transition, not just its final state.  When H60B0 changes from side and bottom to top and side,
  switching bottom off first avoids briefly enabling all three sources.

Run the affected cases while iterating.  Give the reviewer the candidate revision and outstanding questions
while the [integrated checks](../CONTRIBUTING.md#development) run.  After a correction, rerun the checks it
can invalidate.  Reconcile the release gaps, master count and per-model rows in [compatibility](compatibility.md)
against the integrated tree, not the branch that started the migration.

## Independent review

Derive expected successes and refusals from [reference evidence](#reference-code-that-counts), not from the implementation under test.
Check the user-visible result as well as the messages.  Historical replay protects upgrades, not protocol accuracy.

In every mode, review each distinct behaviour once across its callers, including each model's selection.
Start from the SKU and identity, not the author's conclusion.
Use an independent person or a fresh read-only agent with access to the private guide and the candidate.  Review directly;
do not invoke another model workflow.  No edits, devices or external actions.  Independently verify the
[identity fundamentals](#identity-fundamentals), selected route, version boundaries, bytes, replies, confirmation,
controls and effect starts against the model, schema and shared paths.
Challenge each claim with a counterexample.  Look for missing and excessive grants and tests that merely repeat the implementation.
Report identity, user impact, evidence, integration location and a discriminating test for each mismatch to the author.
Keep exact private locations in the private review only.  Separate unverified areas from defects; lack of findings is not
hardware confirmation.  If independent verification is impossible, report the missing evidence and block sign-off.

## Reference code that counts

**Start with the reference, not a guess.** Trace what it reads, writes and accepts as confirmation.
When evidence disagrees, prefer observed behaviour on a real lamp, then reachable code in the reference, then our
code and tests. A passing test proves what we send or read, not what a lamp does. Compare the bytes before calling
anything a match; without evidence, report `unchecked`. State how and why any deliberate change from the reference
helps users.

Reachable reference behaviour is sufficient to implement and test a capability without a lamp or owner report.
Report hardware observations separately from software results.

Only code the reference reaches for the lamp is evidence. A check in a family helper does not show that the
reference calls it for this model. For every check a model cites:

1. **Find what the lamp reaches.** Start from how the reference picks the lamp's entry from its product type or SKU,
   and note every condition that sends a lamp elsewhere (firmware, hardware or protocol ID); each is a check of its own.
2. **Follow the calls** from that entry, and from the other entry points that act on the lamp (connect and
   background reads, groups and automations, multi-lamp control), down to the check.
3. **Prove the check decides.** It counts only if a call chain reaches it for this product type, and no earlier check
   answers first. Otherwise it is *unreachable for this product type*; say so, never "older".
4. **Check the grouping of conditions.** In a chained conditional expression, verify which values each branch returns
   and which checks apply to it.

### Effect capabilities

Name the action the evidence proves for the selected identity: create, edit, import, play or read back.
To claim users can create an effect, trace **New → available editor → Apply** or the equivalent path.
An import compatibility list alone does not prove that the editor offers the effect.

Distinguish a **user-shared effect** from a **guide import**. For code reuse, say which models use the
same editor. Avoid “shared” on its own.

## Evidence for each part

- **Model-specific features:** trace setup, normal use and removal separately, including use after reconnect.
  For each step, record who sends what to whom (integration-to-lamp BLE, lamp-to-lamp BLE, LAN or cloud),
  which action changes the state and how success is confirmed.  Check alternate local routes and fallbacks.
  A BLE identification colour does not prove BLE grouping.  A network call for telemetry does not prove a
  network dependency.  If a required step relies on a network service with no evidenced BLE alternative,
  leave that step out of BLE support and explain why.  Assess already-configured devices independently,
  including role restrictions.  If the dependency is unclear, name the missing evidence rather than ruling it out.
- **Rules:** one per reachable check that changes what the lamp takes. A rule sets only the **facets** that check
  decides: a whole setting, a field (`setting.field`), a mapping entry, or a set member such as
  `capabilities.segment_brightness`. Derive values that follow from another setting. `mirrors`
  names the check concisely without repeating the `When(...)` thresholds. Where we follow a real lamp against the
  reference, the text includes "Deviation:" with the evidence, and `known-problems.md` lists it.
- **Capabilities:** granted only by evidence, listed explicitly. One that some lamps lack is withheld by the rule of
  the check that decides it.
- **Connect reads:** `StandardStatus.connect` lists what a new connection reads once. Trace the result of each
  reference read to its consumer before adding it. A read used only for network setup or update checks does not
  belong in the BLE control path, even if the reference sends it when opening the control page.
  Use the add and control-page reads that supply in-scope identity or state, in [our standard order](architecture.md#31-identity-and-rules):
  `VERSION_READS`, any extra identity reads (such as `WIFI_VERSION_READS` or `Read.PHYSICAL_IC_COUNT`), then
  `status.connection_reads` and `SEGMENT_READS`. Use `optional=True` only where the reference goes on without a reply, as for
  Wi-Fi versions. A required identity read whose opcode must answer but whose value can be empty declares a finite,
  positive `reply_interval` in seconds. It repeats on the same connection at that interval; an empty payload version
  preserves the last known identity. Use `standard_status::payload_version_body` only for versions read from the entire reply payload.
  A model on `STANDARD_READS` needs no declaration. Controls in `Model.setting_reads` are read
  automatically after `connect`; do not list them there. Use `write_only_registers` when a setting has an
  acknowledged write but no evidenced read. Trace the reachable add and control-page paths, and label
  each read BLE or Wi-Fi; do not infer Wi-Fi reads from a generic provisioning flow. Do not query unused values,
  such as a Wi-Fi MAC, serial numbers, schedules, timers or Wi-Fi versions no rule checks.
- **Combined reads:** a lamp whose reference asks for several values in one request names what that reply carries
  in `StandardStatus.bulk` (settings, part flags, segment pages). Its mode read asks for them together.
  By default a combined read requires mode, all declared segment colours, and any gradual value declared in `bulk`;
  other records are optional. `bulk_partial=True` accepts a well-framed reply with missing records and leaves those
  fields unchanged. Confirmation still requires fresh matching values. Each identity declares its own set, as the
  reference asks it.
  When one request bootstraps identity and state together, `StandardStatus.bulk_connect` gives the extra selectors in
  wire order. The connection requires the BLE version pair from that reply; do not send standalone version reads.
- **Kept up to date:** `StandardStatus.polled`, what a held connection asks again and on which clock, and `reread_on`,
  the events after which the connect reads are made again. Both are `STANDARD_POLLED` and today's events unless the
  evidence says otherwise; they are separate from the connect reads, and a value may be in either or both.
- **Confirmation:** `STANDARD_CONFIRM` unless the lamp differs. Prefer a read the lamp answers; `ACK` only for
  write-only values or where a read costs too much (one comment says why). Segment colour temperature is confirmed
  by segment pages, except when a paired mode reply carries each section's colour and Kelvin. Where
  `StandardStatus.kelvin_bars` names two groups of sections, read the mode first:
  its nonzero per-bar Kelvin values override those sections' rendered page colours, as the reference does.
- **DreamView:** set `DreamView.module_addressed=True` only for lamps that address the existing settings through
  module `60`. Use `dreamview_module::command`, `::query` and `::reply` in the corresponding model schema branches.
  The video switch query includes group `01`; it does not switch the group on. Music groups omit the group byte
  on both switch reads and writes, and do not expose video settings. A write acknowledgement matches its
  selector, not a member or transaction, so late acknowledgements for the same selector are indistinguishable.
  An unanswered write that requires acknowledgement retires its subscription before a retry.
  With no evidenced group capacity or member roster, set `max_members=None`: only group settings and brightness
  position zero are writable. Each requires a matching acknowledgement and fresh readback; connection status bytes
  are not evidence of a member's identity or presence. Direct-command lamps keep their existing schema and dialect.
- **Blank-screen timers:** select `Video.blank_screen_timer_choices` only where the reachable editor offers those
  delays. This limits explicit profile authoring, not observed values or restoration.
- **White balance calibration:** `Model.calibrate_white_balance` exposes a one-shot configuration button.
  A write acknowledgement is not completion; only the separate completion report finishes the request.
  With no completion after 30 seconds, the result remains unknown and the action is not replayed.
  Gate `Control.WHITE_BALANCE_CALIBRATED` separately for lamps that can report their calibration status.
  An unanswered first diagnostic read is unknown, not a negative result.  Withhold only that selector again
  after both positive and negative reports and verify that the sensor keeps the last observation.
- **HDR contrast:** `VideoSetting.HDR_CONTRAST` admits four active positions (1–4) on `a9/11`.
  Profiles leave it unchanged unless selected. Disabled or out-of-range reports cannot confirm a write or supply a restorable position.
- **Black-border removal:** declare `VideoSetting.BLACK_BORDER` in `Video.registers` only where the reference
  exposes it, with any Wi-Fi-firmware gate as a separate rule. It uses the shared `a9/0b` boolean setting,
  independent of blank-screen detection. Studio profiles leave it unchanged when omitted; explicit choices
  require fresh matching readback. Live restores a known reported value, never an assumed off default.
- **White-balance positions:** `Video.white_balance` keeps a real gain table or declares `WhiteBalanceScale.DIRECT_POSITION`
  for the direct 1–100 scale. Bounds, the write/query selector and status interpretation follow that shape.
  Direct positions use `a9/06`, require fresh matching readback and have no assumed initial position or endpoint labels.
  Direct writes require matching post-write query evidence, not queued or unsolicited replies.
  Omitted profile and restore values remain unchanged; Live changes a direct position only when its original observed position is known and no request remains pending or unconfirmed,
  so Cancel restores that value rather than fabricated gains.
- **Relative brightness:** when `Video.preserve_edge_pair` is set, the four edge levels share `ae/01` with two other bytes.
  Read the pair before each write and confirm all six bytes with a new query. Never substitute cached values or zeros.
  An unanswered or incomplete pre-write read stops the command before that write or any later profile settings.
  Ordinary edge registers write directly and use acknowledgement rather than a confirmation query.
- **Picture/capture video:** `Video.layout` selects the finite picture-first six-byte selector, retaining the
  existing Movie/Game and full-screen choices.
  `PICTURE_CAPTURE` preserves raw reported capture values; `PICTURE_CAPTURE_NORMALISED` treats only 9 as All and
  everything else as Part, while keeping the raw value in diagnostics.
  `FOUR_STYLE` keeps Movie/Game (0/1) independent of the picture style: Solid (9), Vivid (8), Smooth (10) or Delicate (11).
  Its signed reported style is clamped to 8..11; partial edits preserve that style unless the profile supplies `capture_mode`.
  The reply's fixed byte remains uninterpreted; softness is not brightness.
  Partial changes require a fresh usable current mode, with a known picture, capture and softness in 1..100.
  A complete explicit selection may replace unknown settings; no default is written on connection or refresh.
  Every write needs fresh matching mode readback, not acknowledgement or remembered parameters.
  Studio Live preserves omitted fields until that read, even when the lamp has cached or saved settings.
  Compare bare Movie/Game entry from a recognised non-video mode with switching during playback.
  A named switch must not recall a different source's saved profile.
- **Inline video:** on H605C check firmware 1.00.11 and 1.00.12 with Wi-Fi firmware 1.00.08.
  The four zone bytes can be zero even though manual levels start at 1.  Preserve observed bytes when switching.
  Check the separate zone query independently of how the mode command writes zones.  In recovery, test distinct values
  in both replies, then withhold the separate reply: inline values must remain usable and the independent value unknown.
  Repeat during a static Live preview.  Cancel must not mistake loss of the observation for a change to restore.
- **Paired static colour:** `mode_pair_colour` names a two-section identity whose mode reply carries one RGB and
  Kelvin record per section. Use `paired_colour::ambiguous_reply` when the same selector has a different layout on
  another identity. It preserves both interpretations; the resolved identity chooses one. Its segment writes use
  `segment_mask_pair` and the paired-colour writer. Confirm each declared segment RGB and segment colour temperature
  capability through `Read.COLOUR_MODE`, even when segment pages are not read. Paired mode colours and per-bar Kelvin
  currently require standalone mode replies, not bulk reads.
- **Whole-light colour replies:** when tags `02` and `0d` can both carry either colour layout, map both to
  a sized `whole_colour::ambiguous_reply` as `whole_static` and select `status.mode_colour_layout` by identity.
  This requires standalone `Read.COLOUR_MODE` and `mode_colour`. `FLAGGED` looks up the companion RGB only when
  the flag is 1; an unknown companion yields no colour. `SIGNED_KELVIN` uses its explicit signed value unless it is zero.
- **Upload acknowledgement:** migrated models wait for the final upload acknowledgement before sending the start
  command; a refused or unanswered upload is never started. A1 waits 120 ms before each upload frame and again
  before starting the item. The trailer waits for a 20-byte `a1 02` acknowledgement with status `00` for success.
- **Writers and queries:** where a command or standalone read has more than one frame layout, pick its writer in
  `commands.writers` (`Writers`) or its query in `status.queries` (`Queries`). Both default to standard layouts.
  A rule changes the individual writer or query, not a bundled set of commands. Combined reads use `status.bulk`;
  uploaded effects name their transfer and start in `EffectRoute`. Applying an authored effect, a user-shared
  effect or a guide import may use different wire forms. Record which entry point selects each form,
  and model only paths the integration supports.
  For saved effects, trace the stored destination through both upload and activation. Check a non-default slot
  in the emitted frames before treating a fixed destination from a sharing path as a playback requirement.
  Follow the first parser that accepts the record through controller construction, including constructor
  defaults and overrides. For `A3 02`, test `A3 02 00 01` and `A3 02 01 00` in otherwise valid replies.
  A template checking the fourth byte and a fallback checking the third must reach opposite decisions.
  Neither a refusal nor a missing reply may start playback.
  Check which parser accepts a valid saved record first. A parser also used for sharing may handle ordinary
  saves before a legacy fallback runs. Verify the upload prefix independently of the activation destination.
  Trace Paint separately from palette DIY. A dedicated sketch controller can supply its own activation
  even when saved palettes on the same light require a destination. For controller remaps, compare
  product-type registration with the original SKU fallback before choosing an upload transport.
  A matrix's editable rows and columns need not match either its emitter or segment count. Check row order,
  per-layer lengths, empty cells and frame timing independently. Distinguish an encoded field from a user control:
  H70B1 has a brightness byte per layer, but its editor adjusts the shared background. Trace both ends of each
  slider through the selected caller. On H70B1, speed zero encodes Still, while moving effects accept 1–100.
  Compare the displayed duration, stored milliseconds and uploaded bytes after rounding. Check frame duration
  separately from motion speed and distinguish a local preview from a lamp activation.
  For projector uploads, the catalogue and
  saved editor can share the same subtype while checking different acknowledgement bytes. Test opposing
  values at both offsets before allowing activation.
  Before reporting a missing write, follow the opcode through the model's command dispatch into the imported
  block and check the selector and allowed values there. A matching query or reply alone does not prove a write.
  `PLAIN_MUSIC` uses selector `01`, with RGB only for Spectrum and Rolling and no fixed-colour flag.
  `MASKED_MUSIC` uses selector `11`, with a style byte only for mode `17`, then a fixed-colour flag and optional RGB.
  Neither writer establishes a corresponding receive selector; the model's reply schema follows its separate evidence.
- **Native families:** a lamp with its own effect bodies names each family in `native_families`: body format,
  transfer and upload subtype, as the reference routes it. Its own scenes need only that. Content authored for a
  family is offered only where the family's body format is also in `effects`, with its start; Studio's categories for
  it come from the templates whose family the identity runs, never granted wholesale.
  For `EffectKind.SIZED_PALETTE`, the family instead lists its named `SizedPaletteVariant` options and minimum palette
  sizes. Studio derives speed and conditional direction from the sized format; the lamp's schema still admits the
  upload and its selector independently.
- **Schema:** `write` admits the commands and `Read` queries the model may send (as `guard()` enforces it); standalone
  `0xaa` `status_reply` reuses `standard_status::domain` and `standard_status::colour_mode_body` for the domains the
  model reads, and `notify` documents the lamp's unsolicited `lamp_reports` and combined `bulk_status` records (leaving
  non-goal records inside bulk streams opaque). `doc:` describes wire framing, never model rules. Unknown bytes stay
  opaque (`unknown_*`), with no invented validation. Never edit `protocol/generated/`.
- **Controls and registers:** a configuration or diagnostic control is declared in `Model.controls` from the closed
  `Control` vocabulary. `Model.control_spec` resolves each control's register or read, options and defaults from
  `CONTROL_SPECS`; register write limits derive from those same resolved specs. `CAMERA_CONTROLS` is shorthand
  for a camera lamp's four controls. A control's read follows `status.bulk` or
  `Queries` like any other value, and `tests/models/check.py` enforces what each control requires of the model.
  Every member of `Model.controls` requires direct evidence from a reachable screen or device-settings page for
  that product type in the reference.  Compare the setting with existing controls before
  [proposing a new one](models.md#approval-boundaries).
- **Parts:** only lamps built from physically separate lights the reference switches one by one. Each `Part` key is
  the entity's existing translation key; its segments are the lamp's numbers.
  A combined part writer uses `Part.enable` as a bit position and requires a standalone `Read.PARTS`: each write reads
  all part flags under the device lock, refuses unknown masks and confirms every flag afterwards.
  `StandardStatus.part_dialect=PartDialect.INDEXED` uses `Part.enable` as an individual head index with
  `parts.indexed_enable`, not a bit position.  Its optional standalone `Read.PARTS` reads three independent flags
  through `aa 36`; silence leaves them unknown.  A successful `33 36` opcode acknowledgement confirms only the
  addressed request's current generation, without a fresh read or an observed-state update.
  Its `ee 30` packed report carries whole power and the three head flags independently.
  An unanswered write is not replayed and retires its subscription before another indexed write, because a late
  acknowledgement carries no head index.
  A relative swap writer exposes the `swap_light_bars` service; it is sent once, invalidates the remembered appearance
  and refreshes it even when the acknowledgement is missing.
- **Geometry and recipes:** `Model.geometry` holds `Geometry(sections, lights, fit_layered, configured_strings)`, where
  `sections` is a fixed count or a `SectionLayout` resolved from the installed light count or configured strings times
  lights per string. `lights` is the nominal physical light count, and `fit_layered` fits authored layered uploads to
  the resolved light count. Light-dependent music modes and
  layered presets declare a closed `Recipe` (`Music(recipe=Recipe.RGBIC)`, `layered_recipe=Recipe.RGBIC`) rather than
  pre-building factory values; `resolve()` builds them for the resolved light count alongside any fixed `music.modes`.
  For the distinction between the ordinary recipe, normal templates and grouped seeds, see [Tracing preset ownership](#tracing-preset-ownership).
- **Music variations:** `Music.rgbic.scaled_piano` selects the count-dependent piano key and speed behaviour, and
  `scaled_day_and_night` selects its count, speed and speed limit. Add `positional_day_and_night` when the segment
  picker sets wire speed (clamped to the speed range), the speed picker enables fade only at one, and the gradient
  picker has no wire effect. The piece count stays at its installed-count default. `Music.mode_overrides` changes a selected mode's
  code, without adding modes or requiring a recipe or physical light count. Membership and ordering remain in
  `Music.modes`, so an independent rule can own the roster. Overrides must target the resolved fixed/generated roster,
  whose slugs and composed codes must be unique. Classic colour overrides remain limited to generated inline-colour
  modes; fixed modes accept code overrides only. Selectors declared in `Music.modes` also override recipe selectors,
  with an explicit `mode_overrides` code taking precedence and a colour-only override retaining the inferred code.
  A declaration duplicating a recipe mode must otherwise match it,
  and unchanged standard modes must be the shared `STANDARD_MUSIC_MODES` objects. `MusicMode.palette_range` gives a
  companion mode's editable colour limits;
  its preset, runtime, effects compiler and Studio all use them. A mode's slug names the effect independently of a
  selector that another model may use for a differently named effect.
- **Music colour targets:** `MusicMode.colour_targets` maps each evidenced single-light target to its selector mask.
  Declare it separately for each supported mode and identity, with a matching mask-capable music writer and schema.
  A missing target addresses the whole light; fixed colour is required for a selected target.
- **Palette multi admission:** `PaletteFamily.supports_multi` defaults to fixed `True`; fixed `False` remains
  unsupported. Only `None` takes admission from `PaletteSpec.multi_families`, an optional set of existing family
  byte codes. A gated family requires a non-`None` set; an empty set or omitted code means `False`. Fixed `True`
  codes are permitted no-ops, while fixed `False`, absent or invalid codes are rejected. Family codes must be unique.
  Hardware can own `palette.families`, firmware can own `palette.multi_families`, and protocol can independently
  own the existing single and combined routes. `build()` resolves gated flags after all rules. Only an opted-in
  profile with no effective multi support loses an existing combined route; resolution never inserts a route,
  inherits a transfer or changes fixed profiles that retain the default `multi_families=None`.
  Resolved families retain their original gated policy through dataclass copies and repeated identity builds;
  equally displayed fixed and gated families remain distinct because their future admission differs.
  Targeted edits are independent requests, not an automatic multi-colour transaction.
- **Shared pieces come from `vocab`** (`STANDARD_CONFIRM`, `STANDARD_MUSIC_MODES`, `MUSIC_PALETTE`); never copy them.
  Keep a model-specific spec or preset in `models/<sku>/__init__.py` (using `vocab` constructors) until a second model
  uses it unchanged.  H66A0's grouped presets and editor rules may live together in a sibling module under
  `models/h66a0/`: both online preview and offline save need the same rules, but they serve one model contract.
  A second caller is not necessarily a second model.  If another model needs the same pattern but a different
  menu or editor, reuse the pattern rather than importing H66A0's catalogue.

## Tracing preset ownership

1. Start with the vocabulary and the route.  For a layered preset, find where the model selects its recipe,
   how its light count reaches the builder, and which route uploads and starts the result.
2. Find the nearest implementation.  The ordinary RGBIC layered recipe is one reusable menu: a model explicitly
   selects it and it resolves at that model's light count.  Reuse it when the whole contract matches.
3. Follow consumers and tests before sharing a smaller piece.  Trace a fresh Studio draft through offline
   create/update, then follow an expanded saved record through reopen and apply.  Check model byte records
   for what the lamp receives; the Studio contract tests show what can be saved without a lamp.
4. Compare what can vary independently.  Offering a menu does not itself grant BLE upload.
   H6117 and H61F5 use the normal templates at their respective light counts.
   Normal scene templates bypass free-form fitting.  On apply, normal Bloom (506) sets layers three
   and four to continuous selection using the current light count.  A non-zero applied area on
   layer three gives both half the count, rounded down.  Otherwise use the full count then one light.
   Grouped Bloom keeps its saved geometry.  Upload the other normal layers without the free-form
   fitting pass: variants 20 and 21 retain random selection 30/10 in the third layer even on short strips.
   The editor uses scene 2002, but saved variants 20–32 start with selectors
   501, 501, 502, 503, 503, 504, 504, 505, 506, 506, 506, 507 and 507 respectively.  H66A0's grouped seeds (17–25) instead
   select editor families, colour targets, bounds and defaults.  Fresh grouped input expands at the draft's
   geometry; reopening expanded layers does not reconstruct grouped controls.  A grouped draft overrides
   activation with scene 2002.  After saving, Meteor starts 503, Meteor Shower 504, Bloom 506 and Stack 507.
   Compare the upload and final selector separately before and after saving.  Applying still requires the
   target's grant and compatible geometry.  Share identical pattern construction, not either menu's choices.
