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
   paced uploads) is a protocol fact and stays, declared per partition.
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
| Models | `models/<sku>/` + `models/` vocabulary | Per-SKU schema, revisions, mapping, scene and Studio catalogues (a revision may name another model's folder for its scenes) | Runtime state |
| Protocol | `protocol/`: `blocks/` (shared Kaitai), `writers/`, `generated/` (build output), framing, advertisements | Bytes on the wire | Everything above |

HA requires platform modules at the integration root, so the HA layer stays there rather than in a sub-package.

## 3. A model on disk

```
protocol/blocks/               # shared Kaitai, neutral names (never a SKU name), each with a writer in protocol/writers/
  standard_commands.ksy  standard_queries.ksy  standard_status.ksy  segment_page.ksy  upload.ksy  advertisement.ksy  …
models/
  h617a/
    h617a.ksy                  # imports ../../protocol/blocks; declares this SKU's divergent bodies and enums
    __init__.py                # product facts + revisions + capability mapping (typed Python, §5)
    scenes.json                # scene catalogue (format unchanged from master's scene_catalogues/<SKU>.json)
    studio.json                # Effect Studio facts
    quirks.py                  # optional, rare; a reviewer must justify it
```

Master's schemas (`tools/ble/kaitai/`, including `speculative/`) and scene catalogues are not carried in the rebuild:
each model brings its own over when it migrates, after a critical review of names, fields and cruft. Evidence lives on the model (`experimental`,
`confirmation_issue`), not in a folder name.

- **Revisions are the unit of protocol selection** (survey §4). A model declares ordered partitions that match on
  `{protocol ID, fw range, hw range, subordinate fw (0x20/0x21), encryption mode, original controller, configured identity}`.
  Configured identity covers the H6102 `entry.data` keys. Encryption mode covers the advertisement flag, required
  encryption, the plaintext marker and version 0 meaning plaintext. Product type is not a match input until something
  decodes it.
  Each partition binds one entry per protocol axis: command, ack, status, bulk, setting, effect, music, extended
  static, projector, video, video control, DreamView and codec. It also binds pacing. Every entry defaults from the
  model, so a partition states only what differs. Axes mix freely (H605C does).
  This replaces the 31 revision-policy modules, the `-legacy`/`-pact3` grammar suffixes, `PACT_WIRE_ROUTE_MODELS` and
  most of `protocol_transforms.py`.
- **Model files are typed Python data** (decided 2026-12-03 by spike: smaller, fails at import with file/line, no
  loader; YAML needed 2.5x the validation code and had silent type traps). Shared vocabulary in `models/vocab.py`;
  `models/check.py` validates every model (Kaitai paths exist, params allowed per axis). Axis parameters are typed
  per axis, not free dicts.
- **How a capability becomes bytes:** each shared Kaitai block has one shared Python writer (`protocol/writers/`).
  The model maps a capability to a writer and converter. Every outgoing frame is parsed back with the SKU's own root
  schema before sending, and refused if it doesn't parse. The SKU schema both documents the device and guards it,
  with no per-model admission code.
- **A `pending` partition** applies until identity is resolved. It offers safe bootstrap controls only and reports
  "temporarily not ready", never "unsupported" (CONTRIBUTING:95).
- **Entity existence uses the model-wide union of capabilities**, never the current partition, so entities don't flap
  with identity timing (#373, #569) and legacy cleanup (contract §2.3) can't delete real entities. Partitions only
  decide whether a command is allowed now.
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
- **Govee categorisation:** two terms, neither a model hierarchy.
  - **Protocol ID** (written `10/1`; type and code, formerly "pact"): the lamp reports it (advertisement, marker
    reply, query). It names the protocol its firmware speaks, and is a revision-match input.
  - **Product type** (e.g. `73` for H617A, `70` for H617C/E/F; formerly "goods type"): the vendor's catalogue number for a kind of
    product. Nothing decodes it from the lamp (survey §4), so it is not a match input; master's
    `goods_type_70_scene` rule becomes ordinary fw/hw revisions in each model file.

## 4. Runtime: what replaces the coordinator

Seven small components, each owning one thing, behind one thin `DataUpdateCoordinator` that HA entities subscribe to.

| Component | Owns | Replaces |
|---|---|---|
| `Link` | HA Bluetooth device lookup, `bleak-retry-connector`, hold/release, encryption session, notify subscription | connection code in `coordinator*.py`, client hygiene (#549, #765) |
| `Identity` | Gathering SKU/protocol ID/fw/hw from advertisements and replies; picks the revision partition; when identity may grant writes | `PactIdentityState`, revision policies, identity timing (#418, #569, #634) |
| `DeviceState` | Per-field `observed` and `requested` values with confirmation status; last observed static baseline | expectations, verification, "recovery" machinery |
| `Commands` | intent → mapping → Kaitai writer → frames → send → await declared evidence. The first request goes out at once; later ones coalesce latest-wins per control (CONTRIBUTING:113). Ownership generations let Live/foreground supersede (#812, #708, #740) | builders, transforms, guarded sends |
| `Status` | Decodes notifications/replies with the partition's status type into `status_core` fields → `DeviceState` | 41 status decoders, status code in `coordinator_status.py` |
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
2. **Revision partition** for H618A (protocol 3/1 vs legacy) and H6199 (protocol 1/1 wire route) expressed in the chosen format.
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
