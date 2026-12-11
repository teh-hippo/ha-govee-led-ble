# Models

What a model is made of, and the evidence each part needs. Paths are relative to `custom_components/ha_govee_led_ble/`. The [architecture](rebuild/architecture.md) owns the
design; this page owns the files. Examples: `models/h617a/` (one rule), `models/h618a/` (a labelled
deviation), `models/h6199/` (protocol-ID rules, video and its own writers on protocol 1/1).

## A model's files

A model adds data only. The registry finds `models/<sku>/` and `make protocol` finds its `.ksy`; no test or build list
is edited.

| File | What it holds |
|---|---|
| `models/<sku>/__init__.py` | `MODEL`: typed data, no logic. Everything it may say is in `models/vocab.py`. |
| `models/<sku>/<sku>.ksy` | Every frame the lamp takes and sends, built from `protocol/blocks/`. |
| `models/<sku>/scenes.json` | Its scene catalogue, or none: `Scenes.catalogue` may name a model it shares one with. |
| `manifest.json` | Its Bluetooth name matchers. The discovery test prints the exact lines. |
| `README.md` | Its row in the device table, added by hand when the model ships. |

There is no Studio file: its screens follow from the mapping ([architecture §5.1](rebuild/architecture.md#51-what-studio-knows-about-a-lamp)).

Anything else is a **shared change** (`protocol/blocks/`, `protocol/writers/`, `protocol/converters.py`, `models/`
presets, `services.yaml`, `strings.json` and `translations/en.json`), and the
[architecture](rebuild/architecture.md#2-layers) says where each lives. Make it generic and name it for what it does,
never for a model; stop and confirm before adding new `Model` fields or mechanics in `runtime/`, `effects/`,
`studio/`, `frontend/`, `protocol/frame.py`, `protocol/transport.py`, or integration-root modules. No SKU appears in
`protocol/`, `runtime/`, `effects/`, `studio/`, the HA layer or the panel.

## Reference code that counts

**Reverse engineer first.** What the reference does is the evidence for how a lamp behaves: its frames, when it reads
and writes, what it trusts, how it tells lamps apart. It always comes before guessing or testing by trial. The authority
is a real lamp, then the reference, then our code; a test or a flag in our model proves software, not a lamp. Byte-compare
before calling anything a match; without evidence a claim is `unchecked`, never a match. Improve on the reference only
deliberately, saying how and why.

Only code the lamp reaches is evidence. Where a check sits in the reference proves nothing: screens call checks kept
elsewhere, and much code is reached by no lamp, or by none at all. For every check a model cites:

1. **Find what the lamp reaches.** Start from how the reference picks the lamp's entry from its product type or SKU,
   and note every condition that sends a lamp elsewhere (firmware, hardware or protocol ID); each is a check of its own.
2. **Follow the calls** from that entry, and from the other entry points that act on the lamp (connect and
   background reads, groups and automations, multi-lamp control), down to the check.
3. **Prove the check decides.** It counts only if a call chain reaches it for this product type, and no earlier check
   answers first. Otherwise it is *unreachable for this product type*; say so, never "older".
4. **Read the reference's conditions so their types work.** Chained conditional expressions can print with the wrong
   grouping.

The operator's private guidance says where to start in the reference and how to find an entry; it is never a limit,
and you extend it with what you learn. It stays outside the repository.

## Evidence for each part

- **Protocol IDs:** every one the reference lists for the model's product type.
- **Rules:** one per reachable reference check that changes what the lamp takes (firmware, hardware, protocol ID, Wi-Fi
  versions), never two checks in one rule. It gives only the facets that check decides (a setting, `setting.field` or
  a set member such as `capabilities.segment_brightness`); a value that follows from another is not stated. `mirrors`
  names the check concisely without repeating the `When(...)` thresholds. Where we follow a real lamp against the
  reference, the text includes "Deviation:" with the evidence, and `known-problems.md` lists it.
- **Capabilities:** granted only by evidence, listed explicitly. One that some lamps lack is withheld by the rule of
  the check that decides it.
- **Connect reads:** `StandardStatus.connect`, what a new connection reads once: the reads from the reference's add
  and control-page flows that fill identity and state, in our standard order, not the page's (architecture §3.1):
  versions first (firmware, hardware, then `WIFI_VERSION_READS` when a model's rules test Wi-Fi versions), then power,
  brightness, mode and the segment pages, then other identity extras (such as `Read.PHYSICAL_IC_COUNT`). Exposed
  registers come from `Model.setting_reads` and are read automatically after `connect`; never list them in `connect`,
  and never query provisioning or unused values (Wi-Fi MAC, serial numbers, schedules, timers, or Wi-Fi versions no
  rule checks). Each is required unless the reference goes on without its reply (`optional=True`: the Wi-Fi versions).
  A model on the standard sequence (`STANDARD_READS`) names nothing; one with extras builds it from `VERSION_READS`,
  its extras, `STATE_READS` and `SEGMENT_READS`. Setup is ready after the last required read.
- **Combined reads:** a lamp whose reference asks for several values in one request names what that reply carries
  in `StandardStatus.bulk` (settings, part flags, segment pages). Its mode read then asks for them together and counts
  as answered only when all came; nothing it carries is read again on its own. Each identity declares its own set, as
  the reference asks it.
- **Kept up to date:** `StandardStatus.polled`, what a held connection asks again and on which clock, and `reread_on`,
  the events after which the connect reads are made again. Both are `STANDARD_POLLED` and today's events unless the
  evidence says otherwise; they are separate from the connect reads, and a value may be in either or both.
- **Confirmation:** `STANDARD_CONFIRM` unless the lamp differs. Prefer a read the lamp answers; `ACK` only for
  write-only values or where a read costs too much (one comment says why). Segment colour temperature is always
  confirmed by segment pages.
- **Upload acknowledgement:** `upload_acks` names the uploads (scene, music, each effect kind) the lamp acknowledges
  before its start command; a refused or unanswered one is never started. All of them unless the evidence says the
  lamp does not answer one.
- **Writers and queries:** an action with more than one wire form names its writer in `Writers` (in `commands`), and
  a standalone read with more than one wire form (`colour_mode`, `segments`, `gradual`, `power_on_behaviour` selector
  0 or 2) names its query in `Queries` (in `status`); both default to standard forms, and a rule swaps them by
  version. Never a language switch. Combined reads use `status.bulk`, and an uploaded effect names its transfer and
  start in its `EffectRoute` instead.
- **Native families:** a lamp with its own effect bodies names each family in `native_families`: body format,
  transfer and upload subtype, as the reference routes it. Its own scenes need only that. Content authored for a
  family is offered only where the family's body format is also in `effects`, with its start; Studio's categories for
  it come from the templates whose family the identity runs, never granted wholesale.
- **Schema:** `write` admits the commands and `Read` queries the model may send (as `guard()` enforces it); standalone
  `0xaa` `status_reply` reuses `standard_status::domain` and `standard_status::colour_mode_body` for the domains the
  model reads, and `notify` documents the lamp's unsolicited `lamp_reports` and combined `bulk_status` records (leaving
  non-goal records inside bulk streams opaque). `doc:` describes wire framing, never model rules. Unknown bytes stay
  opaque (`unknown_*`), with no invented validation. Never edit `protocol/generated/`.
- **Controls and registers:** a configuration or diagnostic control is declared in `Model.controls` from the closed
  `Control` vocabulary (`CONTROL_SPECS` binds each `Control` to its `Register` or `Read`, options and defaults;
  `CAMERA_CONTROLS` is shorthand for a camera lamp's four controls). `power_on_behaviour` reads via `status.bulk` on
  combined-read lamps and via standalone `0xaa 0x41` (`Queries.power_on_behaviour`, selector 0 or 2) on standalone
  lamps. `Control.LIGHT_COUNT` exposes cuttable-strip calibration (`Writers.light_count`, `Writers.light_count_cancel`)
  on models with `Model.installed` and factory `Model.lights`, reading `Read.PHYSICAL_IC_COUNT` through `status.connect`
  and updating `lights` and segment counts live. Every member of `Model.controls` requires direct evidence from a reachable screen or device-settings page for
  that product type in the reference; `master`'s flags are never sufficient evidence to include a control, and
  `UNGRADED` is never edited without operator approval. Controls are never force-fit: if the reference exposes
  different options, wire codes, entity kinds or only a subset of controls, stop and report the exact wire and UI
  facts rather than reusing a mismatched `Control` or dropping it.
- **Parts:** only lamps built from physically separate lights the reference switches one by one. Each `Part` key is
  the entity's existing translation key; its segments are the lamp's numbers.
- **Shared pieces come from `vocab`** (`STANDARD_CONFIRM`, `STANDARD_MUSIC_MODES`, `MUSIC_PALETTE`); never copy them.
  Keep a model-specific spec or preset in `models/<sku>/__init__.py` (using `vocab` constructors) until a second model
  uses it unchanged.

## Layout of `__init__.py`

Write `MODEL = Model(...)` directly: its keyword arguments (`segments=15`, `kelvin=KelvinRange(2000, 9000)`,
`lights=30`, `effects=STANDARD_EFFECTS`) already name each value, so single-use values are inlined rather than bound to
module constants.

Bind a private `_NAME` above `MODEL` only when the same value is referenced two or more times (for example `_LIGHTS`
shared across `scenes`, `layered_presets` and `lights`, or `_COMMANDS`, `_STATUS` and rule conditions shared across
cases), ordered logically before `MODEL`:

1. Protocol IDs and shared rule conditions (`_PROTOCOL_IDS`, `_CHIP_3`).
2. Geometry, parts and shared capabilities (`_LIGHTS`, `_SEGMENTS`, `_PARTS`, `_CAPABILITIES`).
3. Shared command, status, music or route values (`_COMMANDS`, `_STATUS`, `_MUSIC_EARLY`, `_PALETTE_ROUTE`).
4. `MODEL`: `sku`, `protocol_ids`, `capabilities`, `commands`, `status`, then `music`, `scenes`, `effects`, `video`,
   `rules` and the rest. Effect Studio's categories follow from `effects`.

## No blobs

Every value sent to a lamp is a named setting; never a hex or byte string to decode, and a comment does not count as
naming it. Colours are named (`RED`, `MUSIC_PALETTE`). A music preset gives its palette and its settings by the names
the music body's schema uses:

```python
MusicMode("piano_keys", 0x34, MusicPreset(MUSIC_PALETTE, {"gradient": 0, "key_count": 15, "speed": 10, ...}))
```

The schema owns the layout and writes the bytes. A field the schema lacks is a schema change first. A scene
catalogue (`scenes.json`) keeps the reference's own encoded scene bodies as data.

## Rules of the form

- A facet a rule gives comes from that rule only and stays at its default on the model: a set member or mapping key
  left out, a setting with no default holding one of the rule's outcomes. Every case is reached by some identity, and
  each facet differs between cases. Rules may change status reads, but not identity reads, retained palette or pacing.
- A rule mentions only what matters to it. Its `otherwise` is a real outcome, never a catch-all for unknown lamps.
- Names say what a thing is ("scene format 1", "segment read-back"), never a version label or a model.
- Tables of wire values are data. Comments only for a why the data cannot show.

## Done

The checks in [CONTRIBUTING](../CONTRIBUTING.md#development) pass, and `tests/models` (the checker and its byte records)
passes for the model. A `tests/models/check.py` failure is an evidence alarm (usually an unrouted screen or `master`
holdover); never relax `check.py` or `Model` invariants unless a real lamp or a reachable reference call chain proves a
lamp breaks them.
