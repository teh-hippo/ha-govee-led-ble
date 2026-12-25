# Model implementation contracts

These are integration contracts, not evidence of device behaviour.  Start with [model evidence](evidence.md).

## Compositional model declarations

- **Selection:** `Product.resolve` evaluates `describe` for one identity.  Use the
  [typed vocabulary](models.md#layout-of-__init__py), not a sequence of overrides on a sibling model.
  Follow the [evidence guide](evidence.md) for exceptions.  Document only user-facing limitations in [known problems](known-problems.md).
- **Capabilities:** `Resolved.capabilities` derives from the selected operations.  An editor, an activation
  command and an observable result are three separate claims.
- **Controls and registers:** each `Resolved.controls` grant needs evidence from a reachable screen or device-settings
  page.  Check existing controls before [proposing a new one](models.md#approval-boundaries).
  `Resolved.control_spec` resolves the register or read, options and defaults from `CONTROL_SPECS`, which also determines
  write limits.  `CAMERA_CONTROLS` selects the four camera controls.  Reads follow `status.bulk` or `Queries`
  like any other value; [`tests/models/check.py`](../tests/models/check.py) enforces the model requirements.

## Status and confirmation

- **Identity reads:** `IdentityPolicy.reads` defaults to `VERSION_READS` (firmware, then hardware).
  Append only the extra identity reads this lamp needs, such as `WIFI_VERSION_READS` or `Read.PHYSICAL_IC_COUNT`.
  Declare `Read.PROTOCOL_ID` when a query supplies the ID.  With `prefer_advertised_protocol_id`, a known advertised
  pair takes precedence and skips the query.  Use `unit.advertised` where a query-only match does not qualify.
  Reads used only for network setup or update checks do not belong in the BLE control path.
  Use `optional=True` only where the reference goes on without a reply, as for
  Wi-Fi versions, or where an owner's lamp is known not to answer. A required identity read whose opcode must answer but whose value can be empty declares a finite,
  positive `reply_interval` in seconds. It repeats on the same connection at that interval; an empty payload version
  preserves the last known identity. Use `standard_status::payload_version_body` only for versions read from the entire reply payload.
- **Initial state:** `StandardStatus.connect` runs after [identity resolution](architecture.md#31-identity-and-rules).
  Its default `STANDARD_READS` comprises `status.connection_reads` and `SEGMENT_READS`, not identity reads.
  Controls in `Resolved.setting_reads` are read
  automatically after `connect`; do not list them there. Their replies are optional except blending. Use `write_only_registers` when a setting has an
  acknowledged write but no evidenced read. Do not query unused values,
  such as a Wi-Fi MAC, serial numbers, schedules, timers or Wi-Fi versions no rule checks.
- **Combined reads:** a lamp whose reference asks for several values in one request names what that reply carries
  in `StandardStatus.bulk` (settings, part flags, segment pages). Its mode read asks for them together.
  By default a combined read requires mode, all declared segment colours, and any gradual value declared in `bulk`;
  other records are optional. `bulk_partial=True` accepts a well-framed reply with missing records and leaves those
  fields unchanged. Confirmation still requires fresh matching values. Each identity declares its own set, as the
  reference asks it.
  When one request bootstraps identity and state together, `StandardStatus.bulk_connect` gives the extra selectors in
  wire order. The connection requires the BLE version pair from that reply; set `IdentityPolicy.reads` to `()`.
  For fixed requests, list the extra records consumed by the model.  `section_chunk` records form a single
  palette in reply order, not individually addressed `SEGMENTS` pages.  They do not replace standalone page
  queries for confirmation.
- **Kept up to date:** `StandardStatus.polled`, what a held connection asks again and on which clock, and `reread_on`,
  the events after which the connect reads are made again. Both are `STANDARD_POLLED` and today's events unless the
  evidence says otherwise; they are separate from the connect reads, and a value may be in either or both.
- **Confirmation:** `STANDARD_CONFIRM` unless the lamp differs. Prefer a read the lamp answers; `ACK` only for
  write-only values or where a read costs too much (one comment says why). Segment colour temperature is confirmed
  by segment pages, except when a paired mode reply carries each section's colour and Kelvin. Where
  `StandardStatus.kelvin_bars` names two groups of sections, read the mode first:
  its nonzero per-bar Kelvin values override those sections' rendered page colours.
- **Section colour:** `StandardStatus.section_colour` describes how a positive mode temperature interacts with
  standalone section pages.  `PAGE` uses page RGB.  `PREFILL` shows the mode tint until each page arrives.
  `TINT` keeps showing the tint over page RGB.  `RETAIN` keeps the combined palette for that temperature while
  accepting new levels.  Without a matching palette, use the reported Kelvin, not stale page RGB.
  A complete combined palette supplies its own RGB.  Never infer a brightness or a successful write from a tint.
  When the lamp leaves a positive temperature for static RGB, wait for fresh colours on sections whose RGB
  was hidden by that temperature before restoring the palette.
  The policy does not select a query, change the connection sequence or grant a capability.

## DreamView and parts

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

## Video layouts and settings

- **Blank-screen timers:** override `Video.blank_screen_timer_choices` only where the reachable editor offers other
  delays. This limits explicit profile authoring, not observed values or restoration.
- **Blank-screen detection:** the integration maps 1 to low brightness and other values to same tone, encoded as 2.
- **White balance calibration:** `Resolved.calibrate_white_balance` exposes a one-shot configuration button.
  A write acknowledgement is not completion; only the separate completion report finishes the request.
  With no completion after 30 seconds, the result remains unknown and the action is not replayed.
  Gate `Control.WHITE_BALANCE_CALIBRATED` separately for lamps that can report their calibration status.
  An unanswered first diagnostic read is unknown, not a negative result.  Withhold only that selector again
  after both positive and negative reports and verify that the sensor keeps the last observation.
- **HDR contrast:** `VideoSetting.HDR_CONTRAST` admits four active positions (1–4) on `a9/11`.
  Profiles leave it unchanged unless selected. Disabled or out-of-range reports cannot confirm a write.
- **Black-border removal:** declare `VideoSetting.BLACK_BORDER` in `Video.registers` only where the reference
  exposes it, with any Wi-Fi-firmware gate as a separate rule. It uses the shared `a9/0b` boolean setting,
  independent of blank-screen detection. Studio profiles leave it unchanged when omitted; explicit choices
  require fresh matching readback.
- **White-balance positions:** `Video.white_balance` keeps a real gain table or declares `WhiteBalanceScale.DIRECT_POSITION`
  for the direct 1–100 scale. Bounds, the write/query selector and status interpretation follow that shape.
  Direct positions use `a9/06`, require fresh matching readback and have no assumed initial position or endpoint labels.
  Direct writes require matching post-write query evidence, not queued or unsolicited replies.
  Omitted profile values remain unchanged.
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
  A named switch must not recall a different source's saved profile.
## Wire layouts and validation

For each resolved identity, declare communication per operation rather than assigning a single mode to the lamp.
`commands.writers` selects how to send.  `status` selects connection reads, polling, queries and observation
layouts, including `part_mask_reply` and `inline_music`.  `confirm` names the evidence required for each
capability or effect.  `status.brightness_reply` converts observed levels; `status.companion_kelvin` selects
the table for flagged colour observations.  `status.reported_kelvin` interprets colours for confirmation,
display and restart.  Keep those decisions independent of the command range and writer.
`commands.kelvin_groups` selects which sections change together, not which sections a reply describes.
Acknowledgement does not imply a matching status value.  Check each direction separately
against its schema, including reports the lamp sends without a request.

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
  Neither writer establishes a corresponding receive selector; follow the [reply evidence](evidence.md#writes-and-replies).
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
  for zero and companion RGB for a negative value.  This describes decoding only, not restoration eligibility.
- **Upload acknowledgement:** migrated models wait for the final upload acknowledgement before sending the start
  command; a refused or unanswered upload is never started. A1 waits 120 ms before each upload frame and again
  before starting the item. The trailer waits for a 20-byte `a1 02` acknowledgement with status `00` for success.
  Modern A3 strip palettes add no delay before upload frames or activation, regardless of hardware.

## Model structure and reusable features

- **Native families:** a lamp with its own effect bodies names each family in `native_families`: body format,
  transfer and upload subtype, as the reference routes it. Its own scenes need only that. Content authored for a
  family is offered only where the family's body format is also in `effects`, with its start; Studio's categories for
  it come from the templates whose family the identity runs, never granted wholesale.
  For `EffectKind.SIZED_PALETTE`, the family instead lists its named `SizedPaletteVariant` options and minimum palette
  sizes. Studio derives speed and conditional direction from the sized format; the lamp's schema still admits the
  upload and its selector independently.
- **Geometry and recipes:** `Resolved.geometry` holds `Geometry(sections, lights, fit_layered, configured_strings)`, where
  `sections` is a fixed count or a `SectionLayout` resolved from the installed light count or configured strings times
  lights per string. `lights` is the nominal physical light count, and `fit_layered` fits authored layered uploads to
  the resolved light count. Light-dependent music modes and
  layered presets declare a closed `Recipe` (`Music(recipe=Recipe.RGBIC)`, `layered_recipe=Recipe.RGBIC`) rather than
  pre-building factory values; `resolve()` builds them for the resolved light count alongside any fixed `music.modes`.
  `Recipe.BULB` keeps a bulb string's declared modes and rescales only their count-dependent piano keys and day and
  night settings.
  Normal templates use the current count without free-form fitting.  Grouped seeds keep their saved geometry.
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
  own the existing single and combined routes.  Resolve gated flags against the selected palette.  Only an opted-in
  profile with no effective multi support loses an existing combined route; resolution never inserts a route,
  inherits a transfer or changes fixed profiles that retain the default `multi_families=None`.
  Resolved families retain their original gated policy through dataclass copies and repeated identity builds;
  equally displayed fixed and gated families remain distinct because their future admission differs.
  Targeted edits are independent requests, not an automatic multi-colour transaction.
- **Shared pieces come from `vocab`** (`STANDARD_CONFIRM`, `STANDARD_MUSIC_MODES`, `MUSIC_PALETTE`); never copy them.
  Share a [common rule](architecture.md#what-is-common-and-what-belongs-to-a-model), not coincidentally equal values.
  Two models can reuse a pattern without sharing a menu or catalogue.

## Scenes, installation and palettes

Where the reference selects scenes by operation, declare `Scenes.operations` instead of `scene_formats`.
Plain and palette scenes use operations 0 and 1 regardless of command version; layered scenes use 2 for version zero
and 3 otherwise. Graffiti and native scenes use 4 and 5 respectively.
Compose scenes use operation 6. Their leading `0a` is the upload subtype, not a second copy of the marker
inside the layered body. Speed options address the same movement, colour and brightness fields as operation 2.
The `51` compound format instead wraps a `0a` side section and a ripple section.  Its `5a` upload omits
both markers and shortens the side length by one.  Each engine looks up speed options by its own record index.

For string installations, choose the required count read from the reply, not the write opcode.
`Read.CONFIGURED_STRINGS` reports a string register.  With `Read.PHYSICAL_IC_COUNT`, a
`ConfiguredStrings` layout derives the select from complete strings without truncating the physical count.
The manual setting takes effect on a successful command acknowledgement.  The alternative
`refresh_installation` button asks for a recount, then reads the count before requesting section pages.

`Control.BRIGHTNESS_MODE` exposes a configuration select for Fixed or Smart brightness.
It reads the lamp's choice on connection and uses the write acknowledgement to confirm changes.
It is separate from the light's brightness level.

`yield spec.actions(via.scene_groups)` enables the lamp's own scene groups.  The runtime reads the layout (`AA 48`) before every
group write and refuses a layout that changed since it was compiled.  Assignments name a scene for every reported group
and are confirmed by the colour-mode reply.  The Studio layout editor is a separate device action: it sends the edit
session open (`33 46 00`), the saved layout (`33 48 01`) and close (`33 46 01`), then reads the layout back.  Each group
keeps at least one light and the groups cover the reported total.  Only groups of ten or more lights can be split.

`PaletteSpec.section_families` selects single and paired section uploads. The single and paired menus are
separate: each paired section has its own family, variant, speed and colours. A family may require a second
palette or a fixed speed. The normal editor uses `EDITOR_ROUTE` for both formats.

`EffectKind.DUAL_SECTION` uses a length-prefixed pair of native sections over A3/58.  Declare a native
family and `DualBody` presets.  A basic preset has only a second section, which also supplies the first
section's temperature or palette.  Advanced presets allow either section to be disabled.  The preset IDs
group the historical section index and menu position as `100 * index + position`.

`PaletteFamily.layout="bulb"` selects a counted single-effect palette uploaded over A3 subtype 58.
Its `fixed_code` overrides the shared palette destination.  These families cannot be mixed with standard palettes.
H7025 checks the fourth byte of A3/58 and A3/41 acknowledgements for success, skipping the prefix before it.
`PaletteSubstyle.palette_min` can increase the family minimum for a specific variation.
`PaletteFamily.secondary_default` supplies a single initial background colour for new palettes.
`ChromaticFamily` separates a saved editor ID from the wire effect and style.
The same effect can have different palette limits, fixed settings and group eligibility in different presets.
Use the resolved family's settings for both standalone and grouped uploads, not another string's matching numeric effect.

Catalogue bodies for native scenes start with a `50` marker that the lamp is never sent.  Set `NativeFamily.marked`
so the runtime checks and removes it.  Keep the catalogue unchanged: saved scene settings are compared with it.
`EffectRoute.positions` is the number of bulbs a group's mask covers, which can be fewer than the lamp has.

H6022 checks absolute byte 2 of A3/58 for catalogue scenes and byte 3 for authored drawings.
Its authored route selects `upload_reply="prefix_status"`, as H6093 does for authored projection.

## Music declarations

`MusicMode.paired` uses two named mode choices from the preset.  The schema orders the parts. A part may select a
`paired_preset` where its parameters differ from the whole-light effect. Each part's length excludes its
mode and length bytes. `part_palettes` overrides `palette` by part name; each selected mode validates its
own colour count. Sensitivity-only updates send just the selector.

`Music.body_format` selects the body and selector dialect for the resolved identity.
Set `MusicMode.counted_palette` when just that mode uses the counted-palette dialect.
Choose the generated mode from the matching schema.  The same number can mean different things on two lamps.
The schema's mode switch selects the parameter record.  `scripts/schema_writers.py` exposes that switch and the
named fields to the writer at generation time.  Changing keyword order must never change the bytes.
Use `MusicParameterSpec.choice` with the generated enum for editable choices.  Provide an explicit subset or order when
the menu differs from the enum.  A fixed `contents` field needs no assignment in the writer.  For conditional fields,
use the generated `fixed_` value only on the path that writes it.
The counted-palette selector carries only mode and sensitivity:
declare no inline colour modes, default colour mode or calm style.  For selector-only modes, omit the preset,
parameters and palette range.
Each editable counted setting must name a preset field and its default must encode the same byte or non-null RGB colour.
