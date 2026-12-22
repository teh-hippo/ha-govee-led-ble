# Models

Start with [evidence](evidence.md) and [upgrade obligations](compatibility.md).
Paths are relative to `custom_components/ha_govee_led_ble/`. The [architecture](architecture.md) owns the
design; this page owns the files. Examples: `models/h617a/` (one rule), `models/h618a/` (a labelled
deviation), `models/h6199/` (protocol-ID rules, video and its own writers on protocol 1/1).

## Approval boundaries

For `add`, cover every reachable capability within the [repository's runtime scope](../CONTRIBUTING.md#repository-non-goals)
across the model's registered identities.  Do not substitute a partial implementation without operator approval.

**Investigate before asking.**  Trace the [reachable reference behaviour](evidence.md#reference-code-that-counts)
and compare existing declarations, writers and Studio editors.  New vocabulary means a concept the integration
cannot yet represent, not a new name or byte layout.  For example, sending an existing drawing in another format
is a new encoding; offering a distinct authoring operation the drawing model cannot express is a new concept.

| Proposed change | Action |
|---|---|
| New opcode, encoding or writer for an existing operation | Proceed |
| New decoder for an existing observation, including the same count in a combined reply | Proceed |
| New preset or protocol variant using existing concepts | Proceed |
| Refactoring or an evidenced fix within scope | Proceed |
| New model field, control, register, intent or effect kind | Ask first |
| New geometry source, identity input or architectural responsibility | Ask first |
| Change of scope, deliberate departure from the reference or compatibility break | Ask first |

If any part needs approval, hold only that part and continue independent work.  Explain what the closest
existing implementation cannot do, the smallest proposed change and its impact on other callers.
The [byte baseline](compatibility.md#the-byte-baseline) still governs `UNGRADED` changes.

## A model's files

For each effect, identify the editor choices separately from the codes that start playback.
Record what a fresh read distinguishes.  A playback number alone does not identify a saved design.
Reuse a preset list only when the variants, order, defaults and geometry agree.
Where a preset overrides the route, declare its editor and saved scene codes and reply layout.
Do not infer a reply layout from the upload number or a scene code from the preset ID.

A model's own files are declarative, apart from an [extension file](architecture.md#what-is-common-and-what-belongs-to-a-model).  The registry finds `models/<sku>/` and `make protocol` finds its
`.ksy` automatically.  For new SKUs, add the [required baseline evidence](compatibility.md#the-byte-baseline).

| File | What it holds |
|---|---|
| `models/<sku>/__init__.py` | `MODEL`: compose typed values from `vocab` and the [model modules](architecture.md#3-a-model-on-disk). |
| `models/<sku>/<sku>.ksy` | Every message the lamp takes and sends, [in its own words](architecture.md#what-is-common-and-what-belongs-to-a-model). |
| `models/<sku>/scenes.json` | Its scene catalogue, or none: `Scenes.catalogue` may name a model it shares one with. |
| `manifest.json` | Its Bluetooth name matchers. The discovery test in [`tests/models/test_models.py`](../tests/models/test_models.py) prints the exact lines. |
| `README.md` | Its SKU in the matching device-support group, added by hand when the model ships. |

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

`Outcome(scene_groups=True)` enables the lamp's own scene groups.  The runtime reads the layout (`AA 48`) before every
group write and refuses a layout that changed since it was compiled.  Assignments name a scene for every reported group
and are confirmed by the colour-mode reply.  The Studio layout editor is a separate device action: it sends the edit
session open (`33 46 00`), the saved layout (`33 48 01`) and close (`33 46 01`), then reads the layout back.  Each group
keeps at least five lights and the groups cover the reported total.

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

`MusicMode.paired` uses two named mode choices from the preset.  The schema orders the parts. A part may select a
`paired_preset` where its parameters differ from the whole-light effect. Each part's length excludes its
mode and length bytes. `part_palettes` overrides `palette` by part name; each selected mode validates its
own colour count. Sensitivity-only updates send just the selector.

**Producing `scenes.json`.** Never copy it from `master`. Fetch the model's own catalogue, one SKU per run, after `make protocol`:

```sh
uv run --no-sync python -m tools.scene_catalogue --sku H6076
```

This is the only network call the tool makes (the vendor's per-SKU catalogue download). It writes `models/<sku>/scenes.json` and
keeps the raw response in `.build/scene_responses/<SKU>.json`, which git ignores. `--replay` rebuilds the file from that saved
response without the network.  The tool refuses a non-200 response, duplicate scene identities, unknown scene types
and malformed speed options.  It omits a speed whose page addresses an absent layer and unsupported raster controls.
A shorter layered SKU variant uses only
the inherited speed pages matching its layers, provided at least one matches.
Read-only downloads directly from Govee for model work are pre-approved for all SKUs, including first runs and refreshes.
Review the diff. A catalogue proves scene identity only,
not transport, activation or readback.

The raw response and [generation rules](../tools/scene_catalogue/rules.py) determine the output.
Do not edit generated JSON.  Previous files serve only as review guards.
Where an entry with `shared_identity` or `music_code` changes, or the download drops scenes the file has, the tool writes nothing and says
which entries, until a reviewer passes `--allow-override-loss` or `--allow-removals`. A missing, invalid, empty or unreachable
response also writes nothing and leaves the saved response alone.

The weekly
[scene catalogue workflow](../.github/workflows/scene-catalogues.yml) runs `scripts/refresh-scene-catalogues.sh`: one request per
committed `scenes.json`.  `uv run --no-sync python -m tools.scene_catalogue --verify-replay` then regenerates every file
in an empty directory from the saved responses and compares bytes.  A failed download or replay blocks the entire proposal.

There is no Studio file: its screens follow from the mapping ([architecture §5.1](architecture.md#51-what-studio-knows-about-a-lamp)).

A change outside the listed model files and entries is a **shared change**. This describes where it belongs,
not whether it needs approval. The [layer guide](architecture.md#2-layers) identifies the layer. Make shared code
generic and name it for what it does, never for a model. No SKU appears in `protocol/`, `runtime/`, `effects/`,
`studio/`, the HA layer or the panel.  Give each shared change its own small commit with a focused test.

**Start with a declaration.** [H617A](../custom_components/ha_govee_led_ble/models/h617a) illustrates the normal
shape: a model schema, a typed declaration selecting building blocks, and its scene catalogue. Copying a similar
lamp's `.ksy` is a fine start, but not evidence: check each message against the reference for the new lamp. A different value, gate or combination expressible
in the declaration is model data, not a reason to change a building block.

Reuse an existing setting or geometry source only when the evidence supports it.  Never invent options to make it fit.
If an existing writer was hard to find, improve its pointer.  Add a second writer rather than a condition inside one.

## Layout of `__init__.py`

Write `MODEL = Model(...)` directly: its keyword arguments (`geometry=Geometry(sections=15, lights=30, fit_layered=True)`,
`kelvin=KelvinRange(2000, 9000)`, `effects=effects.editor_routes`) already name each value, so single-use values are inlined
rather than bound to module constants.

Bind a private `_NAME` above `MODEL` only when the same value is referenced two or more times (for example `_SEGMENTS`
shared across `geometry`, `_PARTS` and rules, or `_COMMANDS`, `_STATUS` and rule conditions shared across
cases), ordered logically before `MODEL`:

1. Protocol IDs and shared rule conditions (`_PROTOCOL_IDS`, `_MATCH_PROTOCOL`).
2. Geometry, parts and shared capabilities (`_SEGMENTS`, `_PARTS`, `_CAPABILITIES`).
3. Shared command, status, music or route values (`_COMMANDS`, `_STATUS`, `_MUSIC_EARLY`, `_PALETTE_ROUTE`).
4. `MODEL`: `sku`, `protocol_ids`, `capabilities`, `geometry`, `commands`, `status`, then `music`, `scenes`, `effects`, `video`,
   `rules` and the rest. Effect Studio's categories follow from `effects`.

## Named fields, not byte strings

Every value sent to a lamp is a named setting; never a hex or byte string to decode, and a comment does not count as
naming it. Colours are named (`RED`, `MUSIC_PALETTE`). A music preset gives its palette and its settings by the names
the music body's schema uses:

```python
MusicMode("rhythm", CountedPaletteMusic.BacklightMode.rhythm, MusicPreset(MUSIC_PALETTE, {"style": 0}))
```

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

The schema owns the layout and writes the bytes. A field the schema lacks is a schema change first. A scene
catalogue (`scenes.json`) keeps the reference's own encoded scene bodies as data.

Native `0x58` uploads can carry layers or a single palette effect.
The single-effect bodies use either a direct variant with named parameters or a length-prefixed variant with conditional direction.
Sharing the upload subtype does not make these bodies interchangeable; the model's declaration must limit the reachable variants and editor values.

## Writing rules

- Only one rule sets a facet. Leave that facet at its default in `Model(...)`: omit a set member or mapping key,
  or use the declared field default. Where a field has no default, use one of the rule's outcomes as the starting
  value. Every case must be reached by some identity, and each facet must vary between cases. What rules may not
  change is in [identity and rules](architecture.md#31-identity-and-rules).
- A rule mentions only what matters to it. Its `otherwise` is a real outcome, never a catch-all for unknown lamps.
- Names say what a thing is ("scene format 1", "segment read-back"), never a version label or a model.
- Use `Outcome` keyword arguments, not string paths.  Omitting a field leaves it unchanged; explicit `None` clears an optional value.
- Keep protocol numbers in the schema.  Share a behaviour only when each device independently supports it, not because two models look similar.

## Done

Demonstrate [mode transitions](evidence.md#mode-transitions) from each relevant starting state.
A valid packet alone does not prove the user can reach that operation.

Run `uv run --no-sync pytest tests/models/ -q` while iterating and follow [CONTRIBUTING](../CONTRIBUTING.md#development).
A `tests/models/check.py` failure is an evidence alarm (usually an unrouted screen or `master`
holdover); never relax `check.py` or `Model` invariants unless a real lamp or a reachable reference call chain proves a
lamp breaks them.
