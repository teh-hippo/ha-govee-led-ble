# 8.0 rebuild architecture (provisional)

Status: **provisional**. Nothing here is locked until H617A, H618A and H6199 pass on HA dev.
Inputs: [compatibility contract](compatibility-contract.md), [issue acceptance cases](issue-acceptance-cases.md),
[survey](survey.md). Where this document and the contract disagree, the contract wins.

## 1. Principles (from the maintainer interview)

1. HA does everything it can: Bluetooth stack and proxies, entities, state, restore, Kelvin maths, storage migration.
   We only teach HA how to talk to Govee devices.
2. Kaitai is the protocol source of truth: one schema per SKU, built from shared blocks with neutral names.
3. A model is data. Its mapping file grants capabilities; importing a block grants nothing.
4. Common code first. Model-specific Python is a last resort, lives inside `models/<sku>/`, and is reviewed as a smell.
5. State is optimistic but marked unconfirmed until the evidence the mapping declares for that capability confirms it
   (§4). Nothing is ever confirmed by a timer. Write pacing that the hardware needs (`packet_write_delay`, reply pacing,
   paced uploads) is a protocol fact and stays, declared on the model (§3.1).
6. Release stays the default connection mode for now (maintainer, 2026-12-03); switching the default to hold is a later,
   separate change. The option is offered on every model.
7. Users see no change: config entries, unique_ids, effect names, storage and the Studio panel path all carry over (contract).

## 2. Layers

Imports only point downward. Nothing enforces this yet; an import-linter check is planned.

| Layer | Package | Owns | Must not know |
|---|---|---|---|
| HA | integration root (`light.py`, `select.py`, …, `config_flow.py`, `__init__.py`) and `studio/` | Entities, services, config flow, diagnostics; Studio sessions, storage, WebSocket, panel and editor contracts | Bytes, SKUs |
| Effects | `effects/` | Effect model, compiled to Runtime intents; reads catalogues from Models | HA, connection |
| Runtime | `runtime/` | Connection, identity, device state, command execution, status decoding | HA entity classes, SKU literals (it receives a resolved model object) |
| Models | `models/<sku>/` + `models/` vocabulary | Per-SKU schema, supported protocol IDs, rules, mapping, scene and Studio catalogues (a model may name another model's folder for its scenes) | Runtime state |
| Protocol | `protocol/`: `blocks/` (shared Kaitai), `writers/`, `generated/` (build output), framing, advertisements | Bytes on the wire | Everything above |

HA requires platform modules at the integration root, so the HA layer stays there rather than in a sub-package.

## 3. A model on disk

```
protocol/blocks/               # shared Kaitai, neutral names (never a SKU name), each with a writer in protocol/writers/
  standard_commands.ksy  standard_queries.ksy  standard_status.ksy  segment_page.ksy  upload.ksy  advertisement.ksy  …
models/
  h617a/
    h617a.ksy                  # imports ../../protocol/blocks; declares this SKU's divergent bodies and enums
    __init__.py                # product facts + protocol IDs + rules + capability mapping (typed Python, §3.1)
    scenes.json                # scene catalogue (format unchanged from master's scene_catalogues/<SKU>.json)
    studio.json                # Effect Studio facts
    quirks.py                  # optional, rare; a reviewer must justify it
```

Master's schemas (`tools/ble/kaitai/`, including `speculative/`) and scene catalogues are not carried in the rebuild:
each model brings its own over when it migrates, after a critical review of names, fields and cruft. Evidence lives on the model (`experimental`,
`confirmation_issue`), not in a folder name.

- **How a lamp is identified and what it may do** is §3.1.
- **Model files are typed Python data** (decided 2026-12-03 by spike: smaller, fails at import with file/line, no
  loader; YAML needed 2.5x the validation code and had silent type traps). Shared vocabulary in `models/vocab.py`;
  `models/check.py` validates every model (Kaitai paths exist, params allowed per axis). Axis parameters are typed
  per axis, not free dicts.
- **How a capability becomes bytes:** each shared Kaitai block has one shared Python writer (`protocol/writers/`).
  The model maps a capability to a writer and converter. Every outgoing frame is parsed back with the SKU's own root
  schema before sending, and refused if it doesn't parse. The SKU schema both documents the device and guards it,
  with no per-model admission code.
- **Entity existence uses the model-wide union of capabilities**, never the current rules' outcome, so entities don't flap
  with identity timing (#373, #569) and legacy cleanup (contract §2.3) can't delete real entities. Rules (§3.1) only
  decide what a lamp may do now.
- **Sources and geometry are first-class mapping facts:** independent light sources (H1771, H60A6 ring, H6053 bars,
  H6093 optics, H60B0 zones), installed `aa 40` count, configured strings. Geometry changes only from `aa 40` or the user's
  selection, never from an advertisement (#548, #560).
- **Write dialects become blocks.** For example, the H6125 and H6181 families get their own Kaitai writers
  (`wire_dreamcolor`, `wire_whole_rgb`) instead of byte rewrites of an H617A frame.
- **Capabilities are explicit facts** in the mapping, replacing the 93 grammar traits and about 50 literal grammar comparisons.
- **One status shape.** `status_core` normalises power, brightness, colour mode, firmware, hardware and segments. The
  `colormode`/`colour_mode` naming drift gets fixed in the blocks.
- **Converters** are shared and named (`brightness_percent`, `brightness_register(20, 254)`, `kelvin_linear(min, max)`, …).
  A model picks one by name and can override its parameters. A new converter goes into the shared set, not into a model.
### 3.1 Identity and rules (proposed 2026-12-04, replaces revision partitions)

**Terms.** Use these words everywhere: code, Kaitai, docs and diagnostics.

| Term | Meaning |
|---|---|
| Model | A product, named by its SKU. One folder per SKU; no assumed overlap between SKUs. |
| Product type | The vendor's catalogue number for a product (H617A 73, H618A 74, H6199 24). Several SKUs can share one. Docs only: nothing reads it from the lamp. |
| Protocol ID | Two numbers the lamp broadcasts, written `10/1`: the **protocol type** (the command-language generation) and the **protocol code** (a smaller revision within it). Always compared whole. |
| Supported protocol IDs | The exact list a model accepts, matching the reference behaviour. |
| Hardware version | The controller's chip and board, fixed at the factory. First number: chip family. Second: chip model. Third: board revision. |
| Firmware version | The software on that chip. Numbering is per chip, so a new chip can start again at `1.00.xx` (H618A on chip `3.08`). |
| Wi-Fi hardware / firmware version | Two extra versions reported by models with Wi-Fi (H6199, queries `0x20` and `0x21`). |
| Identity | Everything the lamp reports about itself: protocol ID, firmware, hardware and any extra versions the model uses. A model may also take values the user configured, and the advertisement's encryption flag, where a model needs them. |
| Rule | A model setting that depends on identity, written as data. |

Retired: **revision**, **partition**, **variant**, **pact**, **goods type**, and the group names `modern`, `hw102`,
`legacy` and `pending`.

**One path for every model:**

1. Learn the identity. The protocol ID comes from advertisements, because HA always listens. Firmware, hardware and any
   extra versions are queried on the first connection. Asking the lamp for its protocol ID is a fallback for when no
   advertisement has carried it yet.
2. Check it. The protocol ID must be on the model's list, and every identity value the model's rules use must be known.
3. Only then send. Otherwise nothing is sent, and the reason is logged and shown in diagnostics.

The protocol ID is checked again on every connection, because a firmware update can change it.
An advertisement without a protocol ID (broadcast version 0, or no magic) is ignored, never treated as a value.

**Rules are data, not code.** Any model setting may vary with identity: how the lamp speaks (a status layout, a write
format) as well as which features it has. A rule states its condition and its two outcomes, mirroring the reference
behaviour, for example "segment read-back: three per page with brightness when firmware is at least 1.06.00 and
hardware at least 1.00.02, otherwise colours only". The conditions a rule may use are:

- protocol ID is one of a list;
- firmware, hardware or a Wi-Fi version is at least a value;
- a version is exactly one of a list;
- chip family or chip model is, or is not, one of a list;
- a configured value or the encryption flag.

Conditions inside one alternative must all hold. A rule may list alternatives, and any one passing is enough.
Versions compare part by part as numbers, the way the reference behaviour compares them, including across chip
families. One shared helper (`models/versions.py`) parses versions and derives chip family and chip model; no model
does its own number handling.

This replaces master's 31 revision-policy modules, the `-legacy`/`-pact3` grammar suffixes,
`PACT_WIRE_ROUTE_MODELS` and most of `protocol_transforms.py`. Pacing is a setting like any other, so a rule can vary it.

**No catch-alls.** A rule's "otherwise" is a written outcome for one setting, never a fallback for unknown lamps:
unknown lamps never get this far, because step 2 stops them. There is no "not known yet" state either, because
identity is complete before anything is sent.

**Deliberate deviations are labelled.** Where a real lamp contradicts the reference behaviour, the rule says so and
points to the evidence. Example: an H618A on protocol 3/1 with hardware 3.08.01 and firmware 1.00.11 gives complete
read-back although its firmware number is below the threshold. Copying a reference quirk is also a recorded decision,
not an accident.

**Names say what a thing is**: "scene format 1", "full scene layer options", never "modern" or "legacy".

**Kaitai.** Where layouts differ, the model's `.ksy` describes each one, and a rule chooses which applies, passed in
as a parameter where a block takes one. Conversions Kaitai cannot describe, such as rewriting layer options an older
lamp does not accept, are named after what they do and switched on by a rule, never by a firmware number in shared
code.

**Examples.**

| Model | Supported protocol IDs | Rules |
|---|---|---|
| H617A | 10/1 | Scene format 1: firmware ≥ 1.06.00 and hardware ≥ 1.00.02. Full scene layer options: firmware ≥ 1.06.00 and hardware ≥ 1.00.03. |
| H618A | 2/1, 3/1 (spoken the same way) | Segment read-back layout, scene format 1 and full scene layer options: firmware ≥ 1.06.00 and hardware ≥ 1.00.02. Deviation: protocol 3/1 on chip family 3 gets complete read-back, four per page. |
| H6199 | 1/1, 2/1, 3/1, 4/1 | Command language: 1/1 differs from the rest. Uploaded scenes and sound effects: protocol 3/1 or 4/1, or firmware ≥ 1.06.01 on chip family 1, or firmware ≥ 1.07.02 on chip family 3 except chip model 04. White balance needs the Wi-Fi versions. |

**Product type** stays a documentation hint about which SKUs may behave alike. It is never a rule input.

**Applying this to what is already rebuilt.** Nothing below exists yet; each item replaces current code.

| Where | Today | Becomes |
|---|---|---|
| `models/vocab.py` | `Revision`, `Match`, `Model.revisions` ("the last is a catch-all"), `revision_for`, `effective` | `Model.protocol_ids` (required), `Rule` with conditions and alternatives, a required Studio decision |
| `models/h617a/__init__.py` | Four groups: `modern`, `hw102`, `legacy`, `pending` | Protocol IDs `{10/1}` and two rules: scene format 1, full scene layer options |
| `models/firmware_version.py` | Firmware parsing only | `models/versions.py`: one parser for every version, plus chip family and chip model |
| `models/check.py` | Checks revisions | Checks protocol IDs, rule conditions and the Studio decision |
| `runtime/identity.py` | Protocol IDs collected but unused; fw/hw; picks a revision | Holds the identity, says whether it is complete and supported, resolves rules |
| `runtime/commands.py` | Sends with `pending` behaviour before identity | Refuses to send until identity is complete and supported, with a logged reason |
| `runtime/intents.py`, `effect_names.py`, `studio/websocket.py` | Read `scenes.command_versions` through the revision | Read the resolved rule outcome |
| `protocol/writers/effect_bodies.py` | `if geometry.v0` in shared code | A named conversion the model's rule switches on |
| `coordinator.py`, `__init__.py`, `light.py` | Effect lists and unique IDs over every revision | The same model-wide union, taken over rule outcomes |
| `diagnostics.py` | Revision name | Identity, whether it is supported, and every rule outcome |
| `config_flow.py` | Accepts any discovered H617A | Decision needed: refuse discovery of an unsupported protocol ID, or set up and show why it is idle |
| `tools/rebuild_baseline/`, `tests/models/test_h617a_baseline.py` | Master contexts with no protocol ID, plus 2/1 and 3/1 contexts that H617A does not support | Contexts on 10/1, plus cases proving that an unsupported or missing protocol ID sends nothing |

## 4. Runtime: what replaces the coordinator

Seven small components, each owning one thing, behind one thin `DataUpdateCoordinator` that HA entities subscribe to.

| Component | Owns | Replaces |
|---|---|---|
| `Link` | HA Bluetooth device lookup, `bleak-retry-connector`, hold/release, encryption session, notify subscription | connection code in `coordinator*.py`, client hygiene (#549, #765) |
| `Identity` | Gathering the lamp's identity (§3.1) from advertisements and replies; whether it is complete and supported, which gates every write | `PactIdentityState`, revision policies, identity timing (#418, #569, #634) |
| `DeviceState` | Per-field `observed` and `requested` values with confirmation status; last observed static baseline | expectations, verification, "recovery" machinery |
| `Commands` | intent → mapping → Kaitai writer → frames → send → await declared evidence. The first request goes out at once; later ones coalesce latest-wins per control (CONTRIBUTING:113). Ownership generations let Live/foreground supersede (#812, #708, #740) | builders, transforms, guarded sends |
| `Status` | Decodes notifications/replies with the status layout the model's rules choose into `status_core` fields → `DeviceState` | 41 status decoders, status code in `coordinator_status.py` |
| `Effects` (runtime side) | Upload sequencing (A3/DIY), effect readback where the device supports it | upload paths in the coordinator |
| `Recovery` | Only what HA does not already do: re-subscribe after reconnect, re-query state after the waiting command is sent. It never infers state. Identity survives a planned release and is re-read by every poll | reconnect/rebaseline chains |

Confirmation rule: the mapping declares, per capability, what confirms it: an ACK, a field reply or segment pages.
It also declares what a mismatch does, which is to re-read, never to accept. An ACK or `aa 05` echo does not
confirm segment Kelvin (#429, #476, #548). Write-only capabilities are confirmed by a delivered, acknowledged write.
Until confirmation, the value stays requested and `assumed_state` is shown. Nothing is confirmed after N seconds.
Fields the device cannot report show `unknown`.

Static baseline (issues rank 1: #745, #451/#715/#716, #776, #806) is owned by `DeviceState` with three sources: an
observed reply, a delivered-and-acknowledged write, or a declared cold read of the retained palette while an effect
runs (`retained_palette_readback` capability). A planned release keeps it, and an unexpected loss discards it
(CONTRIBUTING:152-159). One code path, not spread across admission, attach and reload.

## 5. Spikes before lock-in (cast the net)

Each spike is small and thrown away afterwards; only the decision is kept.

1. **Mapping format:** YAML with a JSON schema vs typed Python declarations, both written for H617A and H618A.
   Judge on Haiku-writability, validation errors, loader code needed and readability for a reviewer.
   *Lean: typed Python, because it needs no loader and gets type checking for free. Data-only, no logic.*
2. **Rules** (§3.1) for H618A (read-back layout by version, plus the protocol 3/1 deviation) and H6199 (protocol 1/1
   wire route, chip-family firmware minimums, Wi-Fi versions) expressed in the chosen format.
3. **One dialect block:** `wire_dreamcolor` for H6125 generated from Kaitai, compared byte for byte against the baseline.

## 6. Effect Studio

Studio is retained, but reworked after the backend. During the backend rebuild, the Studio WebSocket API, the stores,
`apply_custom_effect` and its deployment phases (`applied` only after activation, #684), preview restore and the panel
path stay as the contract specifies. They are backend contracts checked from gate 2. Only the frontend UI may break on
the `rebuild` branch until the rework phase. In the
rework, Studio owns only what HA cannot provide: canvas painting, effect authoring and uploads. Everything else (power,
colour, brightness, scene selection) goes through HA entities and services. Saved data loads as-is; any format change
uses HA's versioned `Store` migration.

## 7. Tests

| Test | What | Where |
|---|---|---|
| Common code | Runtime components with a fake `Link` at the BLE boundary (pytest-homeassistant `MockBleakClient`, `inject_bluetooth_service_info`) | `tests/runtime/` |
| Model consistency | One generic test over every `models/<sku>/`: the schema compiles, every capability maps to a writer/field, converters exist, catalogue codes are valid, Kelvin range declared | `tests/models/test_models.py` |
| End to end | A fake device driven through HA services → frames out → replies in → entity state | `tests/e2e/`, a handful |
| Unique behaviour | Only for `quirks.py` code | beside the quirk |
| Contract | Golden config entries, registry rows, storage files, restore-state from master load unchanged; per-SKU `effect_list` + aliases and per-SKU unique_id snapshots (incl. switch-suffix swap, translation-key number ids) | `tests/contract/` |
| Issue replays | Captured evidence frames for hardware we don't own (57 cases) replayed through `tests/e2e` | `tests/e2e/replays/` |
| Byte baseline | Temporary: per-profile × intent bytes vs `tools/rebuild_baseline/baseline.json`. Fate at the audit gate: §9 | `tools/rebuild_baseline/` |

Not tested: Kaitai output itself, HA internals, one test per device, one test per bug report.
`capture.py` imports master code, so it runs from the reference worktree, not from `rebuild`.

## 8. Gates

1. **Framework:** layers, blocks, runtime components, H617A model only. Unit tests green.
2. **H617A checkpoint (formal):** mounted on HA dev and fully working on hardware, including `apply_custom_effect` and
   Live apply/cancel through the existing WebSocket API. Contract tests pass. Needs a book-of-work approval.
3. **H618A and H6199** on hardware. Revisit every provisional decision here.
4. **Lock-in:** the decisions in §3–§5 become final; then skills and CONTRIBUTING are updated.
5. **Bulk migration:** all remaining models in one pass, checked against the byte baseline and the generic consistency test.
6. **Studio rework.**
7. **Audits:** per-model comparison with master, issue acceptance cases, delete the baseline tool.

## 9. Open questions and known tensions

- **Decided: unowned models (maintainer, 2026-12-03).** During migration, every model must match the byte baseline. Each
  mismatch is traced through old and new code and resolved as either a new-code mistake or a deliberate fix of an
  old bug. At the audit gate, `govee-audit` checks each model against the evidence. After that, the baseline is deleted
  and the owner evidence replays (§7) stay as the permanent guard.
- **Proxy slots under hold:** setup should warn and diagnostics should show slot use.
- **Keep-alive while held** (`coordinator.py:5885`): check whether it is a protocol need or a workaround before carrying it over.
- **Polling while held:** none. Notifications push state; re-query only on reconnect. In release mode, poll only when
  needed (`ActiveBluetoothDataUpdateCoordinator` style), not every 30 s.
- **Evidence marker:** done. `speculative/` stopped meaning anything (196 of 221 schemas, mostly Supported); the
  directory is gone from the rebuild and evidence is per model (`experimental`, `confirmation_issue`).
- **Model inference from title and advertised-model auto-switch** (contract §1.5) are kept for compatibility, but
  isolated in the config-entry setup path.
- **DreamView** writes into other config entries and HA's private store (contract §5). Keep the behaviour, but find a
  public API during the Studio phase.
- **`async_entity_id_changed`** opt-in required by HA 2026.11 for `light.py`: do it in the rebuild.
