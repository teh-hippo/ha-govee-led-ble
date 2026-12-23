# Model evidence

This guide is generic: what to consider and how to navigate.  Record one model's findings in its rules,
tests or [known problems](known-problems.md), never here.

Work in this order: identity, active page, capabilities, behaviour.  Each step decides what the next may compare;
bytes compared on a page the lamp never opens prove nothing.

## Start here

Begin with the failing user action, the exact identity and the observed outcome.  Identity means the SKU, the
advertised name, protocol ID, firmware and hardware.  Keep what the lamp did separate from the reporter's explanation.

Use the [four responsibilities](architecture.md#1-principles) to find the first difference:

| Symptom | First comparison |
|---|---|
| Unexpected bytes or decoded value | Reference message against the model's Kaitai layout, writer and decoded fields. |
| Missing or excessive capability | Reachable reference caller and version checks against the resolved model rules. |
| Valid frames but wrong result | Reference sequence against integration requests, replies, activation and state updates. |
| Setup cancelled while disconnecting | Compare the reported release and the checkout at the failed operation and its cleanup. A teardown stack does not establish why Bluetooth communication failed. |
| Service works but Studio fails | Compare the same inputs through the Studio contract and service before changing device logic. |

Follow the evidence across boundaries.  If Studio offers an invalid value, check both the editor contract and what
the compiler accepts before deciding where to fix it.  Compare against the resolved model and the
[shared identity policy](architecture.md#31-identity-and-rules), not the declaration alone, and distinguish what the
lamp reported, which rules ran and whether the result is a deliberate deviation.

Use the local Git setting `govee.evidenceRoot` to locate the private guide.  Open its `README.md` locally without
printing the setting or including it in reports.  Follow its model index for the exact SKU, its fallback for a missing
brief, then the relevant operation guide.  Check version coverage.  Navigation notes are leads, not proof.
If the location is unset, inaccessible or ambiguous, request the guide from the operator.  Mark dependent claims
[not traced](#say-what-is-missing); do not substitute a similar model.  Keep reusable navigation updates private and only make them when authorised.

## Identity fundamentals

These characteristics decide every later step.  Settle them for every model before any rule, and test one identity
on each side of every split.

1. **Source.**  For every discovered name form, does the reference use, ignore or require the advertised pair?
   Check each prefix's separator and minimum length, and an advertisement without a pair.  Mirror the reference with
   `protocol_id_names`, `require_named_protocol_id` and `original_controller_names`.  If the lamp reports its pair
   only over BLE, use `Read.PROTOCOL_ID` and test an absent reply.
2. **Admission.**  Follow any product type replacement from parsing to the final scan filter.
   A type restored after acceptance cannot admit a lamp.  Test the same raw advertisement under each relevant
   name with a listed pair, a pair from another route, an unknown pair and no pair.  Check Kaitai's decoded
   fields separately from whether setup offers the lamp and whether an existing entry can send commands.
   Include a name the manifest matches but the handler must reject, then check recovery on a valid advertisement.
3. **List.**  List exactly the IDs the reference registers for the product type, including any type the SKU is
   remapped to.
4. **Routes.**  Name the route on each side of every check that sends a lamp elsewhere: protocol type or code
   threshold, name or version.  Each route has its own writes and reply layouts.
5. **Gaps.**  Test what an unlisted ID and an absent ID resolve to.  Replay carries no Bluetooth names and cannot
   grade 1 or 2.

Metadata can identify a model without proving any command works.  Check whether a firmware update can change the
protocol ID, and resolve conflicts for one identity before generalising to other versions.  Check siblings the
reference handles the same way for existing fixes, and apply each correction to all of them.

## Reference code that counts

**Start with the reference, not a guess.**  Trace what it reads, writes and accepts as confirmation.
When evidence disagrees, prefer observed behaviour on a real lamp, then reachable code in the reference, then our
code and tests.  A passing test proves what we send or read, not what a lamp does.  Compare the bytes before calling
anything a match; without evidence, it is [not traced](#say-what-is-missing).  State how and why any deliberate change from the reference
helps users.  Reachable reference behaviour is enough to implement and test a capability without a lamp or owner
report; report hardware observations separately from software results.

### Say what is missing

Do not write "unchecked": it hides which of these is meant.

| Say | Meaning | Status |
|---|---|---|
| **No limit** | The reference applies none to this value. | A finding |
| **Not traced** | We have not followed the reference to an answer. | Unfinished work; blocks sign-off |
| **Not seen on a lamp** | The reference is traced, but no lamp has shown it. | Acceptable; record it in known problems |

The reference works for the lights it supports, so an answer exists.  "It cannot be traced" is not a result.
A garbled or missing method is a limit of the readable copy, not of the reference: read the original package's
instructions for that method, resolve named constants to their numbers, then try the other versions we hold.
Data the reference downloads comes from a service, so compare what that service returns.
Say what you tried and what you will try next.  Ask the operator only when a real lamp is the only source left.

### Find the active page

Only code the reference reaches for the identity is evidence.  A check in a family helper, a similar model's page or
a sharing path does not show that this lamp's page calls it.  For every check a model cites:

1. **Find the page.**  Start where the reference picks the lamp's entry from its product type or SKU, and follow it to
   the screen or controller that opens.  Apply the [identity splits](#identity-fundamentals).
   When two modules claim the same product type, trace which initialiser installs the device-list and pairing
   registrations before following either screen.
2. **Follow the calls** from that page, and from the other entry points that act on the lamp (connect and
   background reads, groups and automations, multi-lamp control), down to the check.
3. **Prove the check decides.**  It counts only if a call chain reaches it for this product type and no earlier check
   answers first.  Otherwise it is *unreachable for this product type*; say so, never "older".
4. **Check the grouping of conditions.**  In a chained conditional expression, verify which values each branch returns
   and which checks apply to it.

## Scope a comparison

Tabulate what the active page and the lamp's settings pages offer: each setting and diagnostic with its writes,
read domains and selectors, BLE or Wi-Fi, and allowed values, against `vocab.Control`.  Start with existing evidence.  Reuse a
[reachable path](#reference-code-that-counts) only for the same revision, caller conditions, wire format, sequence and
replies.  Compare a shared upload once, but check each distinct activation separately.

Privately record each behaviour, identities, expected success and refusal, sources, outcome and remaining gaps.
Distinguish reference evidence, hardware observations, owner reports and software checks.  Count gaps, not permutations.

### Lifecycle and dependencies

Trace setup, normal use and removal separately, including use after reconnect.
For each step, record who sends what to whom (integration-to-lamp BLE, lamp-to-lamp BLE, LAN or cloud),
which action changes the state and how success is confirmed.  Check alternate local routes and fallbacks.
A BLE identification colour does not prove BLE grouping.  A network call for telemetry does not prove a
network dependency.  If a required step relies on a network service with no evidenced BLE alternative,
leave that step out of BLE support and explain why.  Assess already-configured devices independently,
including role restrictions.  If the dependency is unclear, name the missing evidence rather than ruling it out.

## Trace behaviour

### Writes and replies

Before reporting a missing write, follow the opcode through the model's command dispatch in its `.ksy`
and check the selector and allowed values.  A matching query or reply does not prove a write.

For readback, follow the reply dispatch.  Check how the reference handles each field: keeps it raw, clamps it, treats it as zero or nonzero,
ignores it or rejects it.  Kaitai can reject an entire reply over a field the runtime never consumes.

#### How the reference reads a value

Record one of these for every reply field, and copy it: **as reported**, **clamped** (give both ends, or only the
floor), **on only when 1**, **on when not zero**, **ignored**, or **rejects the reply**.  Signed and unsigned bytes
differ above 127, so record that too.

A light's page is everything that reads its replies: the connection reads, the routine refresh, unasked reports and
any parser the page swaps in after connecting.  Two pages can read the same message differently.
Name the messages this light is expected to send.  A general parser that could read another mode does not show that
the light uses it.  List replies for features outside our scope once, as opaque, rather than modelling them.

Give every reply its own type, [separate from the command](architecture.md#what-is-common-and-what-belongs-to-a-model).
Limit a reply value only where the reference rejects it.  Keep unsupported replies opaque;
a shared selector does not establish the same meaning on another model.

A reported speed or scene number alone does not identify rendered content, prove recall without upload or
establish survival across power loss.

### Mode transitions

For each distinct layout, trace entry from another mode, switching, a partial edit, explicit recall and recovery.
Compare selectable ranges separately from the [wire constraints](#writes-and-replies).
Trace where each omitted value comes from, including first use and reconnect.  Exercise the public action at
capability boundaries and compare actual bytes, untouched settings and confirmation with the independent trace.
Include missing replies and refusals.  Reuse cases across identities; test model selection separately.
For changed reply fields, follow a value beyond the user limit through read, retention, partial edit and
Cancel or Effect Off.  Verify whether recovery repeats, converts or omits it without losing other settings.

### Effect capabilities

Name the action the evidence proves for the selected identity: create, edit, import, play or read back.
To claim users can create an effect, trace **New → available editor → Apply** or the equivalent path.
An import compatibility list alone does not prove that the editor offers the effect.

Distinguish a **user-shared effect** from a **guide import**. For code reuse, say which models use the
same editor. Avoid “shared” on its own.

### Uploads and activation

Applying an authored effect, a user-shared effect or a guide import may use different wire forms.  Record which
entry point selects each form, and model only paths the integration supports.
For saved effects, trace the stored destination through both upload and activation.  Check a non-default slot
in the emitted frames before treating a fixed destination from a sharing path as a playback requirement.
Follow the first parser that accepts the record through controller construction, including product-type
dispatch, constructor defaults and overrides.  A parser also used for sharing may handle ordinary saves before
a screen's generic writer runs.
Where two parsers or paths check different acknowledgement bytes, test opposing values at both offsets in otherwise
valid replies; they must reach opposite decisions.  Neither a refusal nor a missing reply may start playback.
Verify the upload prefix independently of the activation destination.
Trace each editor separately from others on the same light: a dedicated controller can supply its own activation
even when other saved effects require a destination.  For controller remaps, compare product-type registration with
the original SKU fallback before choosing an upload transport.
A matrix's editable rows and columns need not match either its emitter or segment count.  Check row order,
per-layer lengths, empty cells and frame timing independently.  Distinguish an encoded field from a user control:
a byte per layer may be adjusted only through a shared setting.  Trace both ends of each slider through the
selected caller; one end can encode a different behaviour, such as Still.  Compare the displayed duration, stored
milliseconds and uploaded bytes after rounding.  Check frame duration separately from motion speed and distinguish a
local preview from a lamp activation.
Speed is a unitless byte the lamp interprets.  Never show or imply a time for it without measurements from that lamp;
a preview may scale with it only as a relative pace.  Do not turn a protocol detail into a question for the user:
first find how the reference fills it in.

### Tracing preset ownership

1. Start with the vocabulary and the route.  For a layered preset, find where the model selects its recipe,
   how its light count reaches the builder, and which route uploads and starts the result.
2. Find the nearest implementation.  The ordinary RGBIC layered recipe is one reusable menu: a model explicitly
   selects it and it resolves at that model's light count.  Reuse it when the whole contract matches.
3. Follow consumers and tests before sharing a smaller piece.  Trace a fresh Studio draft through offline
   create/update, then follow an expanded saved record through reopen and apply.  Check model byte records
   for what the lamp receives; the Studio contract tests show what can be saved without a lamp.
4. Compare what can vary independently.  Offering a menu does not itself grant BLE upload.  Normal templates
   bypass free-form fitting and resolve at the current light count; grouped seeds select editor families and keep their saved geometry.  Compare the upload and final selector separately before and
   after saving: a draft and its saved variant can start different scenes, and an editor can start its own
   scene in both workflows.  Applying still requires the target's grant and compatible geometry.  Share identical pattern construction, not either menu's choices.

## Test cases

Run the affected cases while iterating.  Give the reviewer the candidate revision and outstanding questions
while the [integrated checks](../CONTRIBUTING.md#development) run.  After a correction, rerun the checks it
can invalidate.  Reconcile the release gaps, master count and per-model rows in [compatibility](compatibility.md)
against the integrated tree, not the branch that started the migration.

### Choosing regression cases

Use counterexamples that distinguish plausible implementations:

- Follow both branches of a feature check.  A false result can select a different editor rather than
  disable the feature.  A setting that skips its own read may use a reply fetched at connection time.
- Test confirmation through a complete apply, not just a decoded reply.  An invalid reply is not evidence for a
  setting, and a write acknowledgement cannot repair it.  Compare only the channels the identity writes.
- Distinguish a field in a video mode packet from a separately readable setting, and check version axes against
  their exported identities.
- Trace the notification listener separately from the query and the setting.  An unsolicited report must not
  satisfy a pending query.
- Separate the installation action, reported light count and logical sections, and test counts that expose
  rounding.  Include both ends of the reference's selectable lengths and one count past them.
  An accepted mask bit does not prove a readable section.
- Witness an opt-in on the registered model, unmodified.  A shared test that patches a flag onto a fixture
  proves the shared path, not that the model enables it.
- Compare the catalogue body and its speed metadata separately.
- Test reply ranges and flags at and just beyond the write boundary, using the actual reply layout, not a write
  with a different header.  Test unknown selectors through the reached fallback and verify that the write
  boundary still holds.  Where status is required, exercise the initial command and reconnect.
- When colour writers share a frame layout, use a Kelvin value with a non-white tint to distinguish the direct
  RGB from the companion RGB. Resolve the identity through its advertised name and pair before comparing bytes.
  Follow the selected control's arguments into the writer.  A colour picker can supply an explicit tint where
  a separate illumination control uses the default.  Test the literal bytes, not values from the converter under test.
- Trace an editor choice through the catalogue lookup, its own serialiser, the upload and activation separately;
  a sharing command does not establish what the editor sends.
- Test a transition, not just its final state.

### Triage historical replay

Group replay failures by controller and first differing operation.  Trace one representative failure per group
before changing expectations.  A wrong controller can change brightness, Kelvin limits and every effect route at
once.  Keep unregistered fallback identities separate from registered ones.

## Independent review

Derive expected successes and refusals from [reference evidence](#reference-code-that-counts), not from the implementation under test.
Check the user-visible result as well as the messages.  Historical replay protects upgrades, not protocol accuracy.

In every mode, review each distinct behaviour once across its callers, including each model's selection.
Give reviewers the question, identity, sources and exact candidate SHA, not the expected answer.
For uncommitted work, include a fixed snapshot of the diff and new files.  Compare findings against that
revision, not a moving checkout.
Use an independent person or a fresh read-only agent with access to the private guide and the candidate.  Review directly;
do not invoke another model workflow.  No edits, devices or external actions.  Independently verify the
[identity fundamentals](#identity-fundamentals), selected route, version boundaries, bytes, replies, confirmation,
controls and effect starts against the model, schema and shared paths.
Challenge each claim with a counterexample.  Look for missing and excessive grants and tests that merely repeat the implementation.
Report identity, user impact, evidence, integration location and a discriminating test for each mismatch to the author.
Keep exact private locations in the private review only.  Separate unverified areas from defects; lack of findings is not
hardware confirmation.  If independent verification is impossible, report the missing evidence and block sign-off.

## Evidence for each part

Declare what the trace proved.  These are the vocabulary's choices and what each requires.

### Model grants and rules

- **Rules:** one per reachable check that changes what the lamp takes. A rule sets only the **facets** that check
  decides: a whole setting, a field (`setting.field`), a mapping entry, or a set member such as
  `capabilities.segment_brightness`. Derive values that follow from another setting. `mirrors`
  names the check concisely without repeating the `When(...)` thresholds. Where we follow a real lamp against the
  reference, the text includes "Deviation:" with the evidence, and `known-problems.md` lists it.
- **Capabilities:** granted only by evidence, listed explicitly. One that some lamps lack is withheld by the rule of
  the check that decides it.
- **Controls and registers:** each `Model.controls` grant needs evidence from a reachable screen or device-settings
  page.  Check existing controls before [proposing a new one](models.md#approval-boundaries).
  `Model.control_spec` resolves the register or read, options and defaults from `CONTROL_SPECS`, which also determines
  write limits.  `CAMERA_CONTROLS` selects the four camera controls.  Reads follow `status.bulk` or `Queries`
  like any other value; [`tests/models/check.py`](../tests/models/check.py) enforces the model requirements.

### Status and confirmation

- **Connect reads:** `StandardStatus.connect` lists what a new connection reads once. Trace the result of each
  reference read to its consumer before adding it. A read used only for network setup or update checks does not
  belong in the BLE control path, even if the reference sends it when opening the control page.
  Use the add and control-page reads that supply in-scope identity or state, in [our standard order](architecture.md#31-identity-and-rules):
  `VERSION_READS`, any extra identity reads (such as `WIFI_VERSION_READS` or `Read.PHYSICAL_IC_COUNT`), then
  `status.connection_reads` and `SEGMENT_READS`. Use `optional=True` only where the reference goes on without a reply, as for
  Wi-Fi versions, or where an owner's lamp is known not to answer. A required identity read whose opcode must answer but whose value can be empty declares a finite,
  positive `reply_interval` in seconds. It repeats on the same connection at that interval; an empty payload version
  preserves the last known identity. Use `standard_status::payload_version_body` only for versions read from the entire reply payload.
  A model on `STANDARD_READS` needs no declaration. Controls in `Model.setting_reads` are read
  automatically after `connect`; do not list them there. Their replies are optional except blending. Use `write_only_registers` when a setting has an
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

### DreamView and parts

- **DreamView:** set `DreamView.module_addressed=True` only for lamps that address the existing settings through
  module `60`. Use `dreamview_module::command`, `::query` and `::reply` in the corresponding model schema branches.
  The video switch query includes group `01`; it does not switch the group on. Music groups omit the group byte
  on both switch reads and writes, and do not expose video settings. A write acknowledgement matches its
  selector, not a member or transaction, so a retry relies on the shared
  [correlation rule](architecture.md#4-runtime-responsibilities) to keep a late acknowledgement from answering it.
  With no evidenced group capacity or member roster, set `max_members=None`: only group settings and brightness
  position zero are writable. Each requires a matching acknowledgement and fresh readback; connection status bytes
  are not evidence of a member's identity or presence. Direct-command lamps keep their existing schema and dialect.
- **Parts:** only lamps built from physically separate lights the reference switches one by one. Each `Part` key is
  the entity's existing translation key; its segments are the lamp's numbers.
  A combined part writer uses `Part.enable` as a bit position and requires a standalone `Read.PARTS`: each write reads
  all part flags under the device lock, refuses unknown masks and confirms every flag afterwards.
  `StandardStatus.part_dialect=PartDialect.INDEXED` uses `Part.enable` as an individual head index with
  `parts.indexed_enable`, not a bit position.  Its optional standalone `Read.PARTS` reads three independent flags
  through `aa 36`; silence leaves them unknown.  A successful `33 36` opcode acknowledgement confirms only the
  addressed request's current generation, without a fresh read or an observed-state update.
  Its `ee 30` packed report carries whole power and the three head flags independently.
  An unanswered write is not replayed.  A late acknowledgement carries no head index, so only the shared
  [correlation rule](architecture.md#4-runtime-responsibilities) keeps it from answering another indexed write.
  A relative swap writer exposes the `swap_light_bars` service; it is sent once, invalidates the remembered appearance
  and refreshes it even when the acknowledgement is missing.

### Video layouts and settings

- **Blank-screen timers:** select `Video.blank_screen_timer_choices` only where the reachable editor offers those
  delays. This limits explicit profile authoring, not observed values or restoration.
- **Blank-screen detection:** 1 is low brightness; the reference reads every other value as same tone and sends 2.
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
- **Inline video:** test the inline zone bytes and the separate zone query independently, including a missing
  separate reply and Live cancel.
  Test both first use and re-entry after static RGB: the same non-video reply can follow different video histories.
  Use non-default saturation and capture region and check all inline fields on the wire.
  Check re-entry after optional version reads go silent, after a reported revision change, and from a profile with every setting omitted.
  Drop only the first reply on each connection and check which controls remain available without a cached version.

### Wire layouts and validation

- **Schema:** `write` admits the commands and `Read` queries the model may send (as `guard()` enforces it).
  Standalone `0xaa` `status_reply` uses `standard_status::domain` and selects the body for each read.  List
  the modes this model reports, each with its own reply type.  `notify` documents unsolicited
  `lamp_reports` and combined `bulk_status`, leaving non-goal records opaque.  `doc:` describes wire framing,
  not model rules.  Keep unknown bytes opaque (`unknown_*`), without invented validation.  Never edit `protocol/generated/`.
- **Writers and queries:** where a command or standalone read has more than one frame layout, pick its writer in
  `commands.writers` (`Writers`) or its query in `status.queries` (`Queries`). Both default to standard layouts.
  A rule changes the individual writer or query, not a bundled set of commands. Combined reads use `status.bulk`;
  uploaded effects name their transfer and start in `EffectRoute`.
  `PLAIN_MUSIC` uses selector `01`, with RGB only for Spectrum and Rolling and no fixed-colour flag.
  `MASKED_MUSIC` uses selector `11`, with a style byte only for mode `17`, then a fixed-colour flag and optional RGB.
  Neither writer establishes a corresponding receive selector; follow the [reply evidence](#writes-and-replies).
- **Paired static colour:** `mode_pair_colour` names a two-section identity whose mode reply carries one RGB and
  Kelvin record per section. Use `paired_colour::ambiguous_reply` when the same selector has a different layout on
  another identity. It preserves both interpretations; the resolved identity chooses one. Its segment writes use
  `segment_mask_pair` and the paired-colour writer. Confirm each declared segment RGB and segment colour temperature
  capability through `Read.COLOUR_MODE`, even when segment pages are not read. Paired mode colours and per-bar Kelvin
  currently require standalone mode replies, not bulk reads.
- **Whole-light colour replies:** when tags `02` and `0d` can both carry either colour layout, map both to
  a sized `whole_colour::ambiguous_reply` as `whole_static` and select `status.mode_colour_layout` by identity.
  This requires standalone `Read.COLOUR_MODE` and `mode_colour`. `FLAGGED` looks up the companion RGB only when
  the flag is 1; an unknown companion yields no colour. `SIGNED_KELVIN` uses a positive temperature, direct RGB
  for zero and companion RGB for a negative value.  Check all three cases through Cancel.
- **Upload acknowledgement:** migrated models wait for the final upload acknowledgement before sending the start
  command; a refused or unanswered upload is never started. A1 waits 120 ms before each upload frame and again
  before starting the item. The trailer waits for a 20-byte `a1 02` acknowledgement with status `00` for success.

### Model structure and reusable features

- **Native families:** a lamp with its own effect bodies names each family in `native_families`: body format,
  transfer and upload subtype, as the reference routes it. Its own scenes need only that. Content authored for a
  family is offered only where the family's body format is also in `effects`, with its start; Studio's categories for
  it come from the templates whose family the identity runs, never granted wholesale.
  For `EffectKind.SIZED_PALETTE`, the family instead lists its named `SizedPaletteVariant` options and minimum palette
  sizes. Studio derives speed and conditional direction from the sized format; the lamp's schema still admits the
  upload and its selector independently.
- **Geometry and recipes:** `Model.geometry` holds `Geometry(sections, lights, fit_layered, configured_strings)`, where
  `sections` is a fixed count or a `SectionLayout` resolved from the installed light count or configured strings times
  lights per string. `lights` is the nominal physical light count, and `fit_layered` fits authored layered uploads to
  the resolved light count. Light-dependent music modes and
  layered presets declare a closed `Recipe` (`Music(recipe=Recipe.RGBIC)`, `layered_recipe=Recipe.RGBIC`) rather than
  pre-building factory values; `resolve()` builds them for the resolved light count alongside any fixed `music.modes`.
  `Recipe.BULB` keeps a bulb string's declared modes and rescales only their count-dependent piano keys and day and
  night settings.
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
  uses it unchanged.  Rules several callers of one model need may live in a sibling module under `models/<sku>/`.
  A second caller is not a second model.  If another model needs the same pattern but a different menu or editor,
  reuse the pattern rather than importing the first model's catalogue.
