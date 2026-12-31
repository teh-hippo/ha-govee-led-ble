# Models

Start with [evidence](evidence.md).  The [architecture](architecture.md) owns the design, this page owns a model's files,
and the [implementation contracts](model-contracts.md) say how to represent particular behaviour.
Paths are relative to `custom_components/ha_govee_led_ble/`.

## Approval boundaries

For a new model, cover every reachable capability within the [repository's runtime scope](../CONTRIBUTING.md#repository-non-goals)
across the model's registered identities.  Do not substitute a partial implementation without operator approval.

**Investigate before asking.**  Trace the [reachable reference behaviour](evidence.md#reference-code-that-counts)
and compare existing declarations, writers and Studio editors.  New vocabulary means a concept the integration
cannot yet represent, not a new name or byte layout.

| Proposed change | Action |
|---|---|
| New opcode, encoding or writer for an existing operation | Proceed |
| New decoder for an existing observation | Proceed |
| New preset or protocol ID using existing concepts | Proceed |
| Refactoring, including fields that only represent an existing decision differently | Proceed |
| Fixing a confirmed defect within the existing contract | Proceed |
| New shared `Capability`, `Control`, `Register`, `Read` or `EffectKind` name | Proceed |
| New geometry source, identity input or architectural responsibility | Ask first |
| Change of scope | Ask first |

Ask about the change in behaviour, not the name or number of fields.
The [byte baseline](../tools/rebuild_baseline/README.md#grading-and-retention) still governs `UNGRADED` changes.

A refactor preserves observable behaviour; it does not prove the old behaviour was correct.

## A model's files

| File | What it holds |
|---|---|
| `models/<sku>/__init__.py` | `protocols`, `name_chosen`, `identify`, `connection`, `identity_reads` and `describe`. |
| `models/<sku>/<sku>.ksy` | Every message the lamp takes and sends. |
| `models/<sku>/music.py`, `effects.py`, `video.py` | Its choices, passed directly to its declaration. |
| `models/<sku>/drawing.py` and similar | An editor only it has: an `Editor` with its starting values and the body it writes. |
| `models/<sku>/<what it holds>.py` | [Commands, replies, scene uploads and effect formats](#what-only-one-lamp-does) only it has. |
| `models/<sku>/scenes.json` | Its scene catalogue, or none.  A model plays only its own: its declaration cannot name another's. |
| `manifest.json` | Its Bluetooth name matchers. The discovery test in [`tests/models/test_models.py`](../tests/models/test_models.py) prints the exact lines. |
| `README.md` | Its SKU in the matching device-support group, added by hand when the model ships. |

The registry and `make protocol` find a new folder automatically.  There is no Studio file.
Each new SKU needs the [required baseline evidence](../tools/rebuild_baseline/README.md#grading-and-retention).
Copying a similar lamp's folder is a fine start, but not evidence: check each message and value for the new lamp.

A change anywhere else is a **shared change**.  The [layer guide](architecture.md#2-layers) says where it belongs, and the
[sharing rules](architecture.md#what-is-common-and-what-belongs-to-a-model) say what it may hold.
Keep the change, its callers and its tests in one commit.

### Scene catalogues

After `make protocol`, fetch the model's own catalogue, one SKU per run:

```sh
uv run --no-sync python -m tools.scene_catalogue --sku H6076
```

It writes `models/<sku>/scenes.json` and keeps the raw response in `.build/scene_responses/<SKU>.json`.
`--replay` rebuilds the file from that response without the network.
Read-only downloads directly from Govee for model work are pre-approved for all SKUs.

- Never edit the generated JSON or copy it from another branch.  The [generation rules](../tools/scene_catalogue/rules.py) decide it.
- The tool writes nothing when a scene disappears or an entry with `shared_identity` or `music_code` changes
  in more than its name, until a reviewer passes `--allow-removals` or `--allow-override-loss`.
- The download gives each scene its final name.  Only a lamp's own short list may call a scene something else.
- Review the diff.  A catalogue proves which scenes exist, not how they are sent, started or read back.

The weekly [workflow](../.github/workflows/scene-catalogues.yml) refreshes every committed catalogue.  One failure blocks the whole proposal.

## Layout of `__init__.py`

Use small typed declarations.  See [H6008](../custom_components/ha_govee_led_ble/models/h6008/__init__.py) for a complete example.
In `describe(unit, spec, via, read)`, use `unit` for identity, `spec` for what the lamp offers, `via` for how it is sent
and `read` for what it reports.

- The type checker refuses a missing limit or starting value.  Never add a shared default, or an entry in
  `test_declarations.py`, to make it pass.
- State `spec.layer_limits(...)` when Studio can edit the lamp's layered effects or scenes.  `effects` limits the user's own
  effects and `scenes` limits edited scenes, to the most the lamp's own scenes hold.
- State which reported values mean on, with `read.exactly_one` or `read.not_zero`, for power, for power in a combined reply
  and for every other switch the lamp reports.  One lamp can read the same switch differently in different messages.
- State `palette_colours` with each scene upload: the fewest and most colours the lamp's own palette scenes hold.
- State both ends of every palette speed, and the slot a counted upload names in its body where it repeats none.
- State `confirm_start` on each scene and effect upload route, on each action and on each appearance edit: whether the
  start waits for the upload's answer.
- State `unlit` on sections: what a section picked black is sent as.  It is always shown as black.
- State what confirms each video setting, the lowest section brightness on sections with that control, and the scene kinds
  a scene group takes as an upload.
- State what your own paint or palette body travels as (`own_subtype`), and the sound a preset keeps with a scene.
- State every setting a layer template offers in the lamp's `TemplateEditor`, with the key saved in effects and the title
  Studio shows.  A title may change; a key stays.
- State the title of every light part and dropdown.  Lamps that share a key can show different titles.
- State the name of everything Studio shows for the lamp, such as scene speeds, music and video settings, drawing choices
  and motion controls.  A missing name is refused, never made up.
- State `odd_count` on a lamp that reports a light count: what zero, too many or an unreadable count becomes.
  State `None` where its page never reads one.
- State the `fewest` sections a lamp keeps when it reports no lights.
- Pair each editor with its apply operation.  Declaration order is not command order.
- Select operations with ordinary conditions on [identity](architecture.md#31-identity-and-rules).

## What only one lamp does

Keep it in the lamp's folder and declare it.  Shared code runs it without knowing which lamp it came from.
What a lamp supplies must compare equal to itself: use module functions and frozen values, not lambdas or bound methods.

| The lamp has its own | Declare |
|---|---|
| Steady colour | `StaticColour(write, read, agrees)`: how it is sent, what a reply says and when they agree |
| Music effects, their start command or reply | `spec.music(effects, start)` and `read.music(reader)` |
| Wait before each write of a music request | `spec.music(..., before_write_interval=seconds)` |
| Wait before each write of one editor's or the scenes' requests, the first and the start included | `via.<upload or scene route>(..., before_write_interval=seconds)` |
| The same wait for layers drawn in Studio, required with a layers editor | `via.upload_then_start_as_scene(..., authored_before_write_interval=seconds)` |
| Reply and wait of an action, lamp presets or an appearance edit that uploads | `upload=UploadTerms(reply, before_write_interval=seconds)` |
| How long an upload's answer may take; every lamp states one | `spec.upload_answered_after_last_packet(seconds, packets)` or `spec.upload_answered_from_first_packet(seconds, packets)` |
| Reads answered in another time on some identities | `spec.reads_answered(seconds)`; the others keep `Pacing.read` |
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

## Named fields, not byte strings

Every value sent to a lamp is a named setting, never a hex or byte string to decode.  Colours are named (`RED`, or the lamp's
own `MUSIC_PALETTE`), and a music preset names its settings as the lamp's schema does:

```python
MusicMode("rhythm", _WIRE.BacklightMode.rhythm, MusicPreset(MUSIC_PALETTE, {"style": _WIRE.BacklightStyle.soft}), ...)
```

The schema owns the layout and writes the bytes.  A field the schema lacks is a schema change first.
`scenes.json` keeps the reference's encoded scene bodies as data.

## Done

A model is done when [every check in govee-model](../.github/skills/govee-model/SKILL.md#when-a-model-is-done) holds.
Demonstrate [mode transitions](evidence.md#mode-transitions) from each relevant starting state.

Treat a `tests/models/check.py` failure as an alarm about the declaration.  Never relax `check.py` or a product invariant
unless a reachable call chain in the reference breaks it.
