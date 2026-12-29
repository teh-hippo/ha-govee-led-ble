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
  `Resolved.control_spec` gives the register or read, options, defaults and write limits: the lamp's own where it
  declares them, otherwise `CONTROL_SPECS`.  Reads follow `status.bulk` or `Queries`
  like any other value; [`tests/models/check.py`](../tests/models/check.py) enforces the model requirements.

## Status and confirmation

- **Identity reads:** every folder states `identity_reads`; `connect_reads()` asks for firmware, then hardware.
  Append only the extra identity reads this lamp needs, such as a Wi-Fi version or `Read.PHYSICAL_IC_COUNT`.
  Reads used only for network setup or update checks do not belong in the BLE control path.
  Use `optional=True` only where the reference goes on without a reply, as for
  Wi-Fi versions, or where an owner's lamp is known not to answer. A required identity read whose opcode must answer but whose value can be empty declares a finite,
  positive `reply_interval` in seconds. It repeats on the same connection at that interval; an empty payload version
  preserves the last known identity.
- **Initial state:** `StandardStatus.connect` runs after [identity resolution](architecture.md#31-identity-and-rules).
  It holds the lamp's state reads, not its identity reads.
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
  wire order. The connection requires the BLE version pair from that reply; set `identity_reads = connect_reads(versions=())`.
  For fixed requests, list the extra records consumed by the model.  Where one value is spread over several
  records, the lamp's `OwnProtocol.gathered` puts it together.  It does not replace standalone page queries for
  confirmation.
- **Kept up to date:** `StandardStatus.polled`, what a held connection asks again and on which clock.
  It is `STANDARD_POLLED` unless the evidence says otherwise, which `Reports.polled` declares; it is separate from the
  connect reads, and a value may be in either or both.
- **After power changes outside:** `StandardStatus.power_refresh`, the reads once a poll finds power changed.
  `Reports.after_power_change` names them for either direction, otherwise `Connection.power_refresh` chooses by the new
  power.  Without either, everything is read again.
- **Confirmation:** each lamp states it for every control. Prefer a read the lamp answers; `ACK` only for
  write-only values, values the reference never reads, or where a read costs too much (one comment says why).
  Segment colour temperature is confirmed by segment pages, except when a paired mode reply carries each section's colour and Kelvin. Where
  `StaticColour.white_bars` names two groups of sections, read the mode first:
  its nonzero per-bar Kelvin values override those sections' rendered page colours.
- **Section colour:** `StandardStatus.section_colour` describes how a positive mode temperature interacts with
  standalone section pages.  Without one, pages are always right.  `steady_reply_fills_sections_white` sets every section
  to the temperature's RGB at full level until each page arrives.  `sections_show_white_rgb` keeps showing the
  temperature's RGB over page RGB.  A lamp that does neither supplies its own function.  Without a matching
  palette, use the reported Kelvin, not stale page RGB.
  A complete combined palette supplies its own RGB.  Never infer a brightness or a successful write from a temperature's RGB.
  When the lamp leaves a positive temperature for static RGB, wait for fresh colours on sections whose RGB
  was hidden by that temperature before restoring the palette.
  The policy does not select a query, change the connection sequence or grant a capability.

## DreamView and parts

- **DreamView:** give `spec.sync` the lamp's group commands: `via.separate_group`, or for lamps that address them through
  module `60`, `via.video_group`, `via.movie_first_group` or `via.music_group`.
  Use `dreamview_module::command` and `::query` in the model's schema; its replies are its own.
  The video switch query includes group `01`; it does not switch the group on. Music groups omit the group byte
  on both switch reads and writes, and do not expose video settings. A write acknowledgement matches its
  selector, not a member or transaction, so a retry relies on the shared
  [correlation rule](architecture.md#4-runtime-responsibilities) to keep a late acknowledgement from answering it.
  `max_members` is the reference's member limit for that lamp. Connection status bytes are not evidence of a member's
  identity or presence. Use `via.movie_first_group` where the reference numbers Movie before Game, and
  `dreamview::sample_content_movie_first` in that schema. Direct-command lamps keep their existing schema and dialect.
- **Parts:** only lamps built from physically separate lights the reference switches one by one. Each `Part` key is
  the entity's existing translation key; its segments are the lamp's numbers.
  A combined part writer uses `Part.enable` as a bit position and requires a standalone `Read.PARTS`: each write reads
  all part flags under the device lock, refuses unknown masks and confirms every flag afterwards.
  `INDIVIDUAL_SWITCHES` uses `Part.enable` as an individual head index with
  `parts.indexed_enable`, not a bit position.  Its optional standalone `Read.PARTS` reads three independent flags
  through `aa 36`; silence leaves them unknown.  A successful `33 36` opcode acknowledgement confirms only the
  addressed request's current generation, without a fresh read or an observed-state update.
  Its `ee 30` packed report carries whole power and the three head flags independently.
  An unanswered write is not replayed.  A late acknowledgement carries no head index, so only the shared
  [correlation rule](architecture.md#4-runtime-responsibilities) keeps it from answering another indexed write.
  A relative swap writer exposes the `swap_light_bars` service; it is sent once, invalidates the remembered appearance
  and refreshes it even when the acknowledgement is missing.

## Video layouts and settings

- **Blank-screen timers:** give `via.blank_screen` its own choices only where the reachable editor offers other
  delays. This limits explicit profile authoring, not observed values or restoration.
- **Blank-screen detection:** the integration maps 1 to low brightness and other values to same tone, encoded as 2.
- **One-off actions:** a lamp yields `spec.actions(Action(...))` with its own command, what to read afterwards and what
  those reads must show.  `finished` names the report that ends a slow one, such as white balance calibration: its
  acknowledgement is not completion, and after 30 seconds the result remains unknown and is not replayed.
  A lamp that reports its calibration status declares that sensor in `OwnProtocol.sensors`.
  An unanswered first diagnostic read is unknown, not a negative result.  Withhold only that selector again
  after both positive and negative reports and verify that the sensor keeps the last observation.
- **Settings beside the mode:** a lamp's own picture settings are `VideoControl`s in its `video.py`.  Profiles leave
  them unchanged unless selected, and a report outside their range cannot confirm a write.
- **Black-border removal:** set `border=True` on the video declaration only where the reference
  exposes it, with any Wi-Fi-firmware gate as a separate rule. It uses the shared `a9/0b` boolean setting,
  independent of blank-screen detection. Studio profiles leave it unchanged when omitted; explicit choices
  require fresh matching readback.
- **White-balance positions:** a lamp declares `WhiteBalanceSteps` with its table of gains, or `WhiteBalanceScale`
  for the direct 1–100 scale. Bounds, the write/query selector and status interpretation follow that shape.
  Direct positions use `a9/06`, require fresh matching readback and have no assumed initial position or endpoint labels.
  Direct writes require matching post-write query evidence, not queued or unsolicited replies.
  Omitted profile values remain unchanged.
- **Relative brightness:** when `Video.preserve_edge_pair` is set, the four edge levels share `ae/01` with two other bytes.
  Read the pair before each write and confirm all six bytes with a new query. Never substitute cached values or zeros.
  An unanswered or incomplete pre-write read stops the command before that write or any later profile settings.
  Ordinary edge registers write directly and use acknowledgement rather than a confirmation query.

- **Settings carried by the mode command:** `VideoContract.fresh` is for a lamp whose Movie or Game command repeats every
  picture setting.  `PictureVideo` covers one capture setting, saturation and sound.  The lamp says how a reply reads,
  which capture values exist and what a new source starts from.
  Partial changes require a fresh usable current mode, with a known picture, capture and softness in 1..100.
  A complete explicit selection may replace unknown settings; no default is written on connection or refresh.
  Every write needs fresh matching mode readback, not acknowledgement or remembered parameters.
  Studio Live preserves omitted fields until that read, even when the lamp has cached or saved settings.
  A named switch must not recall a different source's saved profile.

## Wire layouts and validation

For each resolved identity, declare communication per operation rather than assigning a single mode to the lamp.
`commands.writers` selects how to send.  `status` selects connection reads, polling, queries and observation
layouts, including `part_mask_reply` and `read_music`.  `confirm` names the evidence required for each
capability or effect.  `status.brightness_reply` converts observed levels; `StaticColour.read` interprets
steady-colour replies.  `status.reported_kelvin` interprets colours for confirmation,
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
  `commands.writers` (`Writers`) or its query in `status.queries` (`Queries`). Leaving one out sends the shared layout.
  A rule changes the individual writer or query, not a bundled set of commands. Combined reads use `status.bulk`;
  uploaded effects name their transfer and start in `EffectRoute`.
  `via.plain_music` uses selector `01`, with RGB only for Spectrum and Rolling and no fixed-colour flag.
  `via.masked_music` uses selector `11`, with a style byte only for mode `17`, then a fixed-colour flag and optional RGB.
  Neither writer establishes a corresponding receive selector; follow the [reply evidence](evidence.md#writes-and-replies).
- **Steady colour:** each lamp declares a `StaticColour`.  `write` builds the command, `read` turns a reply into a
  `Reading` and `agrees` decides whether a reported colour satisfies the request.  None of them has a default.
  Give the reply an `ambiguous_reply` when the same selector has a different layout on another identity: it
  preserves both interpretations and the lamp's reader chooses one.  A reader that returns each section's colour
  needs the lamp's own writer and confirmation through `Read.COLOUR_MODE`.  Signed, flagged and per-bar readers need
  standalone mode replies, not combined ones.  Decoding a colour does not establish that it can be restored.
- **Modes a controller does not use:** when one schema serves two controllers, a controller that never reports a tag names it
  in `read.mode(unused=...)`.
- **Upload acknowledgement:** models wait for the final upload acknowledgement before sending the start
  command; a refused or unanswered upload is never started. A1 waits as the device page does: 120 ms before
  each upload frame and before starting the item on hardware 1.x and 2.01, and no delay otherwise. The trailer
  waits for a 20-byte `a1 02` acknowledgement with status `00` for success.
  A3 strip palette uploads add no delay before upload frames or activation, regardless of hardware.

## Model structure and reusable features

- **Native families:** a lamp with its own effect bodies names each family in its `NativeEffects`: body format,
  transfer and upload subtype, as the reference routes it. Its own scenes need only that. Content authored for a
  family is offered only where the family's body format is also in `effects`, with its start; Studio's categories for
  it come from the templates whose family the identity runs, never granted wholesale.
  A palette effect with the lamp's own body is an `OwnPaletteFamily` in the lamp's ordinary `PaletteSpec`.
- **Geometry and recipes:** `Resolved.geometry` holds `Geometry(sections, lights, layer_fit, configured_strings)`, where
  `sections` is a fixed count or a `SectionLayout` resolved from the installed light count or configured strings times
  lights per string. `lights` is the nominal physical light count, and `layer_fit` is the lamp's
  own rules for fitting authored layers to the resolved light count; without them, layers are sent as they are.
  Layered presets that follow the light count are a function of it.
  Templates use the current count without free-form fitting, edited or not.
- **Layer templates:** each `LayeredPreset` holds a `TemplateEditor`: the lamp's base layers, a function that applies the
  settings, and each setting (`Colours`, `Level`, `Interval` or `Choice`) with its range and start.  The lamp's folder
  states them all.  Studio draws only those settings, and a saved template keeps the settings rather than the layers.
- **Music effects:** each lamp lists its own, as a tuple or as a function of its installed light count.  Tools such as
  `fountain(lights, fewest_pieces=...)` build common effects; a lamp picks one, changes it with `replace` or writes its own.
  An effect carries its colours, limits, settings, `upload` and, where it differs from the lamp's, its `starts` command.
  Slugs and codes must be unique.  A slug names the effect, not a selector another model may use for something else.
- **Music replies:** `read.music(reader)` says what a music reply means.  Without it, the lamp's schema names the fields.
  Set `confirm` on the music declaration when the reply cannot confirm the effect.
  Scenes and designs take the same `confirm`, for a lamp whose page trusts their acknowledgement and reads no mode back.
- **Music colour targets:** `MusicMode.colour_targets` maps each evidenced single-light target to its selector mask.
  Declare it separately for each supported mode and identity, with a matching mask-capable music writer and schema.
  A missing target addresses the whole light; fixed colour is required for a selected target.
- **Combined palette effects:** `PaletteFamily.supports_multi=False` keeps a family out of combined effects.  Where that
  depends on the firmware or hardware, the lamp passes different families for each identity.  Family codes must be unique.
- **Shared tools come from `vocab`.**  The [sharing rules](architecture.md#what-is-common-and-what-belongs-to-a-model)
  decide what belongs there.  Values that merely match are not shared: repeat them in each lamp.

## Scenes, installation and palettes

Where the reference selects scenes by operation, declare `Scenes.operations` instead of `scene_formats`.
Plain and palette scenes use operations 0 and 1 regardless of command version; layered scenes use 2 for version zero
and 3 otherwise. Graffiti and native scenes use 4 and 5 respectively.
Compose scenes use operation 6. Their leading `0a` is the upload subtype, not a second copy of the marker
inside the layered body. Speed options address the same movement, colour and brightness fields as operation 2.
A lamp that sends them another way supplies `SceneRoute.compose`.

For string installations, choose the required count read from the reply, not the write opcode.
`Read.CONFIGURED_STRINGS` reports a string register.  With `Read.PHYSICAL_IC_COUNT`, a
`ConfiguredStrings` layout derives the select from complete strings without truncating the physical count.
The manual setting takes effect on a successful command acknowledgement.  The alternative
`refresh_installation` button asks for a recount, then reads the count before requesting section pages.

`Control.BRIGHTNESS_MODE` exposes a configuration select for Fixed or Smart brightness.
It reads the lamp's choice on connection and uses the write acknowledgement to confirm changes.
It is separate from the light's brightness level.

A lamp enables its own scene groups by yielding a `SceneGrouping` with its commands.  The runtime reads the layout (`AA 48`) before every
group write and refuses a layout that changed since it was compiled.  Assignments name a scene for every reported group
and are confirmed by the colour-mode reply.  The Studio layout editor is a separate device action: it sends the edit
session open (`33 46 00`), the saved layout (`33 48 01`) and close (`33 46 01`), then reads the layout back.  Each group
keeps at least one light and the groups cover the reported total.  Only groups of ten or more lights can be split.

`PaletteSpec.combined_families` offers a different menu when effects are combined.  Where each combined effect plays on
its own part of the lamp, `combined_names` names those parts and each has its own family, style, speed and colours.
`PaletteSubstyle.palette_min` can increase the family minimum for a specific style.
`PaletteFamily.secondary_default` supplies a single initial background colour for new palettes.
An `OwnPaletteFamily` in the lamp's folder checks its own settings, builds its body and tells Studio its controls.
Its `studio()` can limit a setting to some styles (`styles`) or to another setting's value (`when`).
It can do the same for the secondary colours with `secondary_styles` and `secondary_when`, and name them with `secondary_label`.
Studio drops hidden settings and secondary colours from the saved content.
Its saved editor ID can differ from the wire effect and style.
The same effect can have different palette limits, fixed settings and group eligibility in different presets.
Use the resolved family's settings for both standalone and grouped uploads, not another string's matching numeric effect.

Catalogue bodies for native scenes start with a `50` marker that the lamp is never sent.  Set `NativeFamily.marked`
so the runtime checks and removes it.  Keep the catalogue unchanged: saved scene settings are compared with it.

H6022 checks absolute byte 2 of A3/58 for catalogue scenes and byte 3 for authored drawings.
Its authored route selects `upload_reply="prefix_status"`, as H6093 does for authored projection.

## Music declarations

`MusicMode.parts` gives each named part its own list of modes, colours and limits.  Build it with `music_for_parts`.
The lamp's schema orders the parts and owns their layouts.  Each part's length excludes its mode and length bytes.
`part_palettes` overrides `palette` by part name; without either, a part starts with its own mode's colours.
At least one part must play an effect.  Sensitivity-only updates send just the selector.

Wrap effects that use the counted-palette dialect in `counted_palette(...)`.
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
