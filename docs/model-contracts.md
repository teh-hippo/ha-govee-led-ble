# Model implementation contracts

How to represent behaviour already [proven from the reference](evidence.md).  These are not evidence of device behaviour.

## Declarations

- `Product.resolve` evaluates `describe` for one identity, and `Resolved.capabilities` follows from the selected operations.
- An editor, a start command and an observable result are three separate claims.
- Each control needs evidence from a reachable screen or settings page.  Check existing controls before
  [proposing a new name](models.md#approval-boundaries).
- Values that merely match are not shared: repeat them in each lamp.

## Status and confirmation

- **Identity reads:** every folder states `identity_reads`; `connect_reads()` asks for firmware, then hardware.
  Append only the extra reads a rule needs.  Use `optional=True` only where the reference goes on without a reply.
  Where the lamp must answer but the value can be empty, give a `reply_interval` in seconds; the read repeats on the same
  connection, and an empty version keeps the last known one.
- **State reads:** the reads after identity are worked out from what the lamp declares it reports.  `read.on_connect` states
  them where the lamp needs its own order.  Readable settings follow and are optional, except blending.
  Name a setting that is written but never read in `write_only_registers`.  Do not read values we do not use.
- **Combined reads:** `StandardStatus.bulk` names what one combined reply carries.  A reply missing a declared record fails,
  unless `bulk_partial=True`, which leaves missing fields unchanged.
  Where one request gives identity and state together, use `bulk_connect` and `identity_reads = connect_reads(versions=())`.
  Where one value is spread over several records, `OwnProtocol.gathered` puts it together.
- **Polling:** `read.polled` states what a held connection asks for again, where it differs from the integration's
  [schedule](architecture.md#6-polling-and-other-decisions).
- **After power changes outside:** `read.after_power_change` or `Connection.power_refresh` names the reads.  Without either,
  everything is read again.
- **Confirmation:** each lamp states it for every control.  Prefer a read the lamp answers.  Use `ACK` for write-only values,
  values the reference never reads, or where a read costs too much.
- **Section colour temperature** is confirmed by section pages, or by a mode reply that carries each section's colour and Kelvin.
  With `StaticColour.white_bars`, read the mode first: its nonzero Kelvin values override the page colours.
- **Section colour policy:** `StandardStatus.section_colour` says what a temperature in the mode reply does to section pages.
  Without one, pages are always right.  `steady_reply_fills_sections_white` sets every section to the temperature's RGB
  until its page arrives.  `sections_show_white_rgb` keeps showing that RGB over the page's.  Any other lamp supplies its own.
  Never infer a brightness or a successful write from a temperature's RGB.  When the temperature ends, wait for fresh
  colours on the sections it hid.

## DreamView and parts

- **DreamView:** give `spec.sync` the lamp's group commands: `via.separate_group`, `via.video_group`,
  `via.movie_first_group` (Movie is numbered before Game) or `via.music_group`.  Its schema uses the matching
  `dreamview_module` types.  `max_members` is the reference's limit for that lamp.
  A music group has no group byte and no video settings.  Reading the video switch does not switch the group on.
  A connection status byte does not prove which member it is, or that it is there.
- **Parts:** only for physically separate lights the reference switches one by one.  Each `Part` key is a translation key.
  - A combined writer uses `Part.enable` as a bit.  Each write reads all flags first, refuses unknown ones and confirms every flag.
  - `INDIVIDUAL_SWITCHES` uses `Part.enable` as a head number.  Its acknowledgement confirms only that request.
- A command that swaps bars is sent once and always followed by a refresh.

An unanswered write here is never replayed, because a late acknowledgement does not say which request it answers.

## Video layouts and settings

- **Blank screen:** the lamp states its delays, detections and starting values.  They limit what a user asks for, not what
  the lamp may report.  A reported detection of 1 is low brightness; any other value is same tone, written as 2.
- **Black-border removal:** `via.black_border(start=...)`, only where the reference offers it.
- **White balance:** `WhiteBalanceSteps` holds a table of gains, `WhiteBalanceScale` a direct position.
  Direct positions need a fresh matching reply to a read made after the write.
- **Settings a profile leaves out stay unchanged.**  This includes black border, white balance and the lamp's own `VideoControl`s.
- **Whole mode commands:** `VideoContract.fresh` is for a lamp whose Movie or Game command repeats every picture setting.
  The lamp says how a reply reads, which capture values exist and what a new source starts from.
  A partial change needs a fresh usable mode reply; a complete selection does not.  Each write needs a matching mode reply.
- **Edge brightness:** with `Video.preserve_edge_pair`, the four levels share a message with two other bytes.  Read those before
  each write and never replace them with cached values or zeros.  Without a complete reading, stop before writing.
- **One-off actions:** `spec.actions(Action(...))` states the command, what to read afterwards and what that must show.
  `finished` names the report that ends a slow one; its acknowledgement is not completion.

## Wire layouts and validation

Declare communication for each operation, not one mode for the lamp.  Sending, reading and confirming are separate choices.

- **Schema:** `write` holds the commands and `Read` queries the model may send.  Each mode it reports has its own reply type.
  `notify` documents reports the lamp sends unasked.  Keep unknown bytes opaque (`unknown_*`), without invented checks.
  Never edit `protocol/generated/`.
- **Writers and queries:** pick them in `commands.writers` and `status.queries`.  Leaving one out sends the shared layout.
  A rule changes one writer or query, not a bundle.  A writer does not establish the matching [reply](evidence.md#writes-and-replies).
- **Steady colour:** `StaticColour.write` builds the command, `read` turns a reply into a `Reading` and `agrees` decides
  whether a reported colour satisfies the request.  Give the reply an `ambiguous_reply` when two identities lay out the same
  selector differently.  Decoding a colour does not establish that it can be restored.
- **Modes a controller does not use:** name them in `read.mode(unused=...)` when one schema serves two controllers.
- **Uploads:** wait for the final acknowledgement before sending the start command.  A refused or unanswered upload is never
  started.  The lamp states any wait between frames.

## Effects and geometry

- **Native effects:** each family in `NativeEffects` states its body format, transfer and upload subtype.  Two families can
  share a subtype and still have different bodies.  A lamp's own scenes need only that; authored content also needs the format
  in `effects` with its start.  `NativeFamily.marked` removes the catalogue's marker byte, which a lamp is never sent.
- **Geometry:** `Resolved.geometry` holds `Geometry(sections, lights, layer_fit, configured_strings)`.  `sections` is a fixed
  count or a `SectionLayout`, `lights` the nominal physical count, and `layer_fit` the lamp's rules for fitting authored layers
  to the resolved count; without them, layers are sent as they are.  Templates use the current count and are never fitted.
- **Templates:** a `TemplateEditor` holds the base layers, a function that applies the settings, and each setting with its range
  and start.  Studio draws only those settings, and a saved template keeps the settings, not the layers.
- **Palette effects:** a `PaletteFamily` carries its own limits, styles and starting colours, and a style can raise the minimum.
  `supports_multi=False` keeps it out of combined effects.  `combined_families` offers a different menu there, and
  `combined_names` names the parts each one plays on.
  An `OwnPaletteFamily` checks its settings, builds its body and tells Studio its controls, including which styles or
  settings show each one.  Studio drops hidden settings from the saved content.
- **Upload replies:** where the status is not in the usual place, the route states it with `upload_reply`.
- **Presets:** identify the editor's choices separately from the codes that start playback.  Do not infer a reply layout from
  an upload number, or a scene code from a preset ID.

## Scenes and installation

- Where the reference selects scenes by operation, declare `Scenes.operations` instead of `scene_formats`:

  | Operation | Scene |
  |---|---|
  | 0, 1 | Plain, palette |
  | 2, 3 | Layered at version zero, layered otherwise |
  | 4, 5, 6 | Graffiti, native, composed |

- **Strings:** `Read.CONFIGURED_STRINGS` reports the number of strings.  With `Read.PHYSICAL_IC_COUNT`, a `ConfiguredStrings`
  layout works it out from complete strings and keeps the physical count.
- **Scene groups:** a lamp yields a `SceneGrouping` with its commands.  The layout is read before every group write, and a
  layout that changed is refused.  An assignment names a scene for every reported group.

## Music declarations

- Each lamp lists its effects, as a tuple or a function of its light count.  An effect carries its colours, limits, settings,
  `upload` and, where it differs, its `starts` command.  Slugs and codes are unique within a lamp; the same number can mean
  something else on another.
- `read.music(reader)` says what a reply means.  Set `confirm` where the reply cannot confirm the effect.
- `MusicMode.colour_targets` names the lights a fixed colour can be sent to.  Without a target, it goes to the whole lamp.
- `music_for_parts` gives each part its own modes, colours and limits; `part_palettes` sets a part's colours.  At least one part
  must play.
- `counted_palette(...)` wraps effects whose start command holds only a code and a sensitivity, so they declare no colour mode
  or calm style.  Each setting names a preset field and starts from the same value.
- Use `MusicParameterSpec.choice` with the schema's enum for choices, with an explicit subset or order when the menu differs.
- Changing only the sensitivity sends just the selector.
