# Models

Start with [evidence](evidence.md) and [upgrade obligations](compatibility.md).
Use the [implementation contracts](model-contracts.md) to represent the behaviour established for each identity.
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

## Refactoring and behavioural fixes

**Refactor the mapping without changing what a lamp does.**  Compare the simplest declaration with the exceptions
before choosing a shared structure.  For example, an identity plan must accommodate both standalone version queries
and a combined reply that also carries state.
Capture current behaviour before editing, then migrate matching declarations and their callers together.
Check the same inputs before and after: discovery and refusal, resolved capabilities, command bytes and reported state.
Check what setup can offer across the model separately from what Home Assistant and Studio offer on one resolved lamp.
Matching results show that the migration preserved behaviour, not that the old behaviour was correct.

**Correct behaviour separately.**  Trace the [reachable operation](evidence.md#reference-code-that-counts) from
the identity that selects it through the command, reply and resulting state.
Reproduce the mismatch with a focused failing case, then fix every caller that shares the fault.
Do not change an expected result just to make a migration pass.

While the design is changing, run the smallest checks that answer the open question.
Once it settles, protect the observable behaviour rather than the arrangement of fields.
Review the [responsibilities](architecture.md#1-principles) independently and run the
[completion checks](../CONTRIBUTING.md#development) on the integrated change, not once per SKU.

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
`studio/`, the HA layer or the panel.  Keep each shared change, its callers and focused tests in one coherent commit.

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
4. `MODEL`: `sku`, `identity=IdentityPolicy(protocol_ids=...)`, `capabilities`, `geometry`, `commands`, `status`,
   then `music`, `scenes`, `effects`, `video`, `rules` and the rest.
   Put discovery conditions and [identity reads](model-contracts.md#status-and-confirmation) together under `identity`.
   Studio's categories follow from capabilities, effect routes and scene groups, not a second SKU list.

## Named fields, not byte strings

Every value sent to a lamp is a named setting; never a hex or byte string to decode, and a comment does not count as
naming it. Colours are named (`RED`, `MUSIC_PALETTE`). A music preset gives its palette and its settings by the names
the music body's schema uses:

```python
MusicMode("rhythm", CountedPaletteMusic.BacklightMode.rhythm, MusicPreset(MUSIC_PALETTE, {"style": 0}))
```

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
