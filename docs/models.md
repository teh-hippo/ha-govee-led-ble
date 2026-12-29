# Models

Start with [evidence](evidence.md).
Use the [implementation contracts](model-contracts.md) to represent the behaviour established for each identity.
Paths are relative to `custom_components/ha_govee_led_ble/`. The [architecture](architecture.md) owns the
design; this page owns the files. Examples: `models/h617a/` (shared operations), `models/h618a/` (a documented
deviation), `models/h6199/` (protocol selection, video and its own writers on protocol 1/1).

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
| Refactoring, including fields that only represent an existing decision differently | Proceed |
| Moving a model's lists, defaults or presets into shared code | Ask first |
| Adding an option, kind or branch to shared code because one lamp differs | [Let the lamp supply it](#what-only-one-lamp-does) instead |
| Fixing a confirmed defect within the existing contract | Proceed |
| New shared `Capability`, `Control`, `Register`, `Read` or `EffectKind` name | Gate review |
| New geometry source, identity input or architectural responsibility | Ask first |
| Change of scope | Ask first |

Ask about the change in behaviour, not the name or number of fields.
The [byte baseline](compatibility.md#the-byte-baseline) still governs `UNGRADED` changes.

## Refactoring and behavioural fixes

A model's lists, defaults, presets and one-off abilities stay in its folder, even where two models match today.
A change to one model should touch only that folder.

Migrate related declarations and callers together.  A refactor preserves observable behaviour;
it does not prove the old behaviour was correct.

Base corrections on the [reachable operation](evidence.md#reference-code-that-counts).
Distinguish what setup offers across a model from what the connected lamp can do.
Fix the cause wherever it applies.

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
| `models/<sku>/__init__.py` | `protocols`, `name_chosen`, `identify`, `connection` and `describe` using the [typed vocabulary](architecture.md#3-a-model-on-disk). |
| `models/<sku>/<sku>.ksy` | Every message the lamp takes and sends, [in its own words](architecture.md#what-is-common-and-what-belongs-to-a-model). |
| `models/<sku>/music.py`, `effects.py`, `video.py` | The choices it offers where they are not the standard set, passed directly to its declaration. |
| `models/<sku>/drawing.py` and similar | An editor only it has: an `Editor` with its Studio defaults and the body it writes. |
| `models/<sku>/<what it holds>.py` | [Commands, replies, scene uploads and effect formats](#what-only-one-lamp-does) only it has. |
| `models/<sku>/scenes.json` | Its scene catalogue, or none: `Scenes.catalogue` may name a model it shares one with. |
| `manifest.json` | Its Bluetooth name matchers. The discovery test in [`tests/models/test_models.py`](../tests/models/test_models.py) prints the exact lines. |
| `README.md` | Its SKU in the matching device-support group, added by hand when the model ships. |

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
not whether it needs approval. The [layer guide](architecture.md#2-layers) identifies the layer. Follow the
[sharing rules](architecture.md#what-is-common-and-what-belongs-to-a-model) and name shared code for what it does.
No SKU appears in `protocol/`, `runtime/`, `effects/`, `studio/`, the HA layer or the panel.

Run every test after a shared change.
Keep the change, its callers and focused tests in one coherent commit.
A change inside one lamp's folder needs that lamp checked against the reference and its tests while you work.

**Start with a declaration.** [H617A](../custom_components/ha_govee_led_ble/models/h617a) illustrates the normal
shape: a model schema, a typed declaration selecting building blocks, and its scene catalogue. Copying a similar
lamp's `.ksy` is a fine start, but not evidence: check each message against the reference for the new lamp. A different value, gate or combination expressible
in the declaration is model data, not a reason to change a building block.

Reuse an existing setting or geometry source only when the evidence supports it.  Never invent options to make it fit.
Use separate writers for different wire layouts.

## Layout of `__init__.py`

Use **compositional model declarations**: small typed descriptions of capabilities, operations and observations.
Declare `protocols`, `name_chosen` and `identify` with no defaults; see [identity and rules](architecture.md#31-identity-and-rules).
Declare extra [identity reads](model-contracts.md#status-and-confirmation) in `identity_reads`.
`connection` describes link behaviour.  In `describe(unit, spec, via, read)`, use `unit` for identity and menus,
`spec` for what the product offers, `via` for how to perform it and `read` for observations.
See [H6008](../custom_components/ha_govee_led_ble/models/h6008/__init__.py) for a complete example.
Give shared builders this lamp's limits and starting values, such as `hopping(lights, brightness=Span(0, 50, 25), ...)`.
If a value is missing the type checker refuses it.  State it in the lamp; never add a shared default or an entry in `test_declarations.py` to make it pass.
State `spec.layer_limits(...)` when Studio can edit the lamp's layered effects or scenes.  Built-in ones over the limits still play.
State every setting a layer template offers in the lamp's `TemplateEditor`; `models/layer_patterns.py` holds only ways to build and edit layers.
Pair each editor with its apply operation.  Declaration order is not command order.

## What only one lamp does

Keep it in the lamp's folder and declare it.  Shared code runs it without knowing which lamp it came from.
What a lamp supplies must compare equal to itself: use module functions and frozen values, not lambdas or bound methods.

| The lamp has its own | Declare |
|---|---|
| Steady colour | `StaticColour(write, read, agrees)`: how it is sent, what a reply says and when they agree |
| Music effects, their start command or reply | `spec.music(effects, start)` and `read.music(reader)` |
| Wait before each write of a music request | `spec.music(..., before_write_interval=seconds)` |
| Wait before each write of one editor's or the scenes' requests, the first and the start included | `via.<upload or scene route>.with_before_write_interval(seconds)`; an `counted_upload` transfer keeps its fixed 120 ms wait |
| Brightness algorithm in every layer of an authored layered effect | `via.<upload>.with_authored_brightness_algorithm(n)` |
| One-value setting | `Setting(name, writer=..., spec=...)`; the name is the lamp's to choose |
| Setting with several values | `OwnProtocol(settings=...)`, sent as `SetOwn` |
| Command for any other request, or its own reading of a reply | `OwnProtocol(commands=..., replies=...)` |
| Way of reporting or confirming its part switches | `PartStatus(...)` |
| Scene upload | A `SceneRoute` with `native_upload` |
| Effect editor | `Menu(name, editor=Editor(...))` |
| Palette effect with its own settings or body | An `OwnPaletteFamily` |
| Music upload | `MusicMode(upload=...)` |
| Effect format, also used by its scenes | An `OwnBody` and its family's `read` |

An editor also sends Studio its choices, ranges and labels.  Studio draws what it receives.

## Names

A name says what happens on the wire or to state, so the lamp's folder reads without opening shared code.

- Name the behaviour: what is sent, read or decided, and under which condition.
- Never name a time, era, source or audience: no `early`, `modern`, `legacy`, `new`, `v2` or reference terms.
- Never use a word that needs a glossary: no `tint`, `variants`, `extra` or `misc`.
- A condition in a name states the condition: `not_mode_0b`, not `unless_early`.
- A shared helper name holds no lamp, family or kind.  A lamp-owned name may say what the lamp does.

| Unclear | Says what happens |
|---|---|
| `colour_from_section_pages_tag_0b_unconfirmed` | `colour_from_section_pages_not_mode_0b` |
| `retained_palette` | `section_pages_report_static_appearance_in_any_mode` |
| `rgbic_layers_with_variants` | A menu in the lamp's folder, named for its entries |

New and renamed shared names pass a [gate review](review.md).

## Named fields, not byte strings

Every value sent to a lamp is a named setting; never a hex or byte string to decode, and a comment does not count as
naming it. Colours are named (`RED`, `MUSIC_PALETTE`). A music preset gives its palette and its settings by the names
the music body's schema uses:

```python
MusicMode("rhythm", _WIRE.BacklightMode.rhythm, MusicPreset(MUSIC_PALETTE, {"style": 0}))
```

The schema owns the layout and writes the bytes. A field the schema lacks is a schema change first. A scene
catalogue (`scenes.json`) keeps the reference's own encoded scene bodies as data.

Native `0x58` uploads can carry layers or a single palette effect.
The single-effect bodies use either a direct variant with named parameters or a length-prefixed variant with conditional direction.
Sharing the upload subtype does not make these bodies interchangeable; the model's declaration must limit the reachable variants and editor values.

## Selecting operations

Use ordinary conditions on [identity](architecture.md#31-identity-and-rules) to select typed operations.
Keep independent decisions separate: a controller may allow section writes without reading section pages.
Reuse an existing operation when its parameters, target and confirmation match.  Otherwise the lamp
[supplies its own](#what-only-one-lamp-does).  Wire layout belongs in the schema.
Compare the [operation inventories](evidence.md#compare-operation-inventories) before calling the model complete.

## Done

Demonstrate [mode transitions](evidence.md#mode-transitions) from each relevant starting state.
A valid packet alone does not prove the user can reach that operation.

A `tests/models/check.py` failure is an evidence alarm (usually an unrouted screen or `master`
holdover); never relax `check.py` or product invariants unless a real lamp or a reachable reference call chain proves a
lamp breaks them.
