# Architecture

## 1. Principles

This project is a bridge between Govee lights and Home Assistant.  The reference decides how a lamp behaves.
Home Assistant decides how a light is found, represented and controlled.
Match the reference's protocol and behaviour, not its interface.  Behaviour that differs from the reference is a defect.

| Owner | Decides | Does not decide |
|---|---|---|
| Kaitai: [blocks](../custom_components/ha_govee_led_ble/protocol/blocks/) and each lamp's `.ksy` | Message boundaries, fields, signs, and which layouts may be written | Which lamp is present or what to offer |
| The lamp's folder | How to identify it, what it offers, every limit, menu, label and starting value, how each operation is sent, what replies mean and what confirms a write | How to manage a connection, queue a request or publish state |
| [Integration](../custom_components/ha_govee_led_ble/runtime/) | Collects observations, runs what the lamp declared, matches requests to replies | Anything particular to a lamp |
| Studio | Editing, using the capabilities the integration sends it | What a lamp can do |

An ordinary model needs its `.ksy`, a typed Python declaration, its scene catalogue and tests for what it does not share.
Bluetooth, Home Assistant entities and Studio need no change.

- Use Home Assistant for Bluetooth discovery and proxies, entities, state restore, setup retries, polling,
  colour-temperature bounds and versioned storage.
- Every outgoing frame is checked against the lamp's own schema before it is sent.
- Show a requested value as unconfirmed until the lamp gives the evidence its folder asks for.  A timer never confirms a write.
- A valid frame does not prove the lamp accepts it in this mode, or that an upload started playing.
- Tests preserve expectations established elsewhere.  They do not establish device behaviour.
- [Compatibility](compatibility.md) describes the effect of an upgrade.  It never justifies wrong behaviour.
  Only the `migration/` setup bridge may convert old saved data.

### What is common and what belongs to a model

Changing one model must not change another, even where two are identical today.

| Common | The model's own |
|---|---|
| Bluetooth, framing, checksum, encryption and splitting uploads | Every message it sends or reads, and what each field means |
| Connection, scheduling, confirmation and state | Which modes it has and how it treats an unknown one |
| Units, such as RGB or a percentage, and plain arithmetic | Limits, starting values, presets, menus, labels and version rules |
| Home Assistant entities and Studio | Code for an ability no other lamp has |

**Models own their behaviour.  Shared code is a set of verbs that a model picks and gives every particular.**

- **A verb never supplies, guesses or falls back to a particular,** and never asks which lamp it is working for.
  Branching on a kind, family or option name is still asking.
- **State everything.**  Shared declarations have no default for a choice.  Leaving something out means the lamp does not
  offer it, or sends the shared wire layout.  `test_declarations.py` lists the few exceptions.
- **A unit is not a choice.**  Shared code may know that a percentage runs from 0 to 100 or that a byte ends at 255.
  A narrower limit, a starting value or a menu belongs to the lamp, even where every lamp has the same one.
- **Repeat choices, not machinery.**  Two lamps may hold identical menus and limits.  Bluetooth, retries, confirmation
  and arithmetic stay in one place.
- **Shared tools are optional.**  A lamp picks one or supplies its own, and shared code cannot tell which.
- **Prove shared behaviour for every lamp that uses it.**  There are no families: a look-alike can read one byte differently.

When a lamp differs, change its folder.  Change shared code only when its own job is wrong or incomplete for the lamps
using it, after [another agent reviews it](review.md).

**Extension files.**  A special ability gets a file named after it, such as `video.py`.  It imports only `models`,
`protocol` and its own files, never another model, Home Assistant or Bluetooth, and holds no state.

**Commands and replies are different messages,** even where their bytes match.  A lamp's `.ksy` has a type for each.

| | Command | Reply |
|---|---|---|
| Purpose | Stop us sending something wrong | Learn what the lamp says |
| What may refuse it | Structure, and any value the reference never sends | Only what tells one message from another |
| Values | What a user asks for is limited where they ask | Read [as the reference reads them](evidence.md#how-the-reference-reads-a-value) |

When the reference repeats a reported value in a later command, so do we, unchanged.  That field carries no limit in the
command.  [One test](../tests/models/test_replies.py) checks every model.

**Blocks and writers.**  Each block in `protocol/blocks/` is a layout one shared writer fills in, and names its numbers.
The lamp's own `.ksy` then has to accept the result, so changing a block cannot quietly change what a lamp is sent.
A lamp that needs different bytes gets a different writer, never a rewrite of another lamp's frame.
A layout only one lamp has belongs in that lamp's `.ksy`, filled in by its extension file.
A model's types only read, unless its `meta` says `-builds-messages: true`.

**Unexpected messages.**  A lamp that sends something its `.ksy` does not cover stays available; only the affected value is
unknown.  A colour-mode reply it cannot read still answers the read, with the mode unknown.  It confirms no write and is
never saved as a static colour.  [`runtime/unexpected.py`](../custom_components/ha_govee_led_ble/runtime/unexpected.py) sorts what arrived:

| What arrived | Diagnostics | Repair notice |
|---|---|---|
| A mode the model does not describe, or a message it describes but cannot read | Yes | Once seen on two connections |
| A message the model does not describe, such as a timer set elsewhere | Yes | No |
| A damaged frame | Yes | No |

Each light has one notice, which goes once those messages can be read.  Record the kind of message, never its bytes.
Declare reply types independently of sent modes.  The shared list of mode numbers only names them.

## 2. Layers

Paths are relative to `custom_components/ha_govee_led_ble/`.  Imports only point downward; `tests/test_layers.py` checks them.

| Layer | Package | Owns | Must not know |
|---|---|---|---|
| Home Assistant | integration root and `studio/` | Entities, services, config flow, diagnostics; Studio sessions, storage, WebSocket and panel | Bytes, SKUs |
| Effects | `effects/` | Effects, templates and scene content compiled to runtime intents | Home Assistant, connection |
| Runtime | `runtime/` | Connection, identity, state, commands, decoding | Entity classes, SKUs |
| Models | `models/<sku>/` and the `models/` vocabulary | Each lamp's schema, rules, declarations and catalogues | Runtime state |
| Protocol | `protocol/` | Bytes on the wire | Everything above |

**Where a shared change lives:**

- **Layouts, writers and scales:** `protocol/blocks/`, `protocol/writers/`, `protocol/converters.py`.  One frame's header,
  checksum and schema check are in `protocol/frame.py`; uploads of several frames are in `protocol/transport.py`.
- **Declarations:** `models/product.py` defines the vocabulary.  `Product.resolve` runs a model's `describe` for one `Unit`
  and returns a `Resolved` product.
- **Connection, identity and state:** `runtime/link.py`, `identity.py`, `state.py`, `device.py`.
- **Commands:** `runtime/intents/` builds frames, `operations.py` defines expected results, `commands.py` coordinates,
  `policy.py` decides, `exchange.py` matches writes to replies and `status.py` decodes replies.
- **Studio:** `studio/saved.py` manages saved effects, `device.py` builds device views and `live.py` owns previews.
- **Entities, services and translations:** the platform modules and `services.py`, with `strings.json` and
  `translations/en.json` for each new part, register, service or error.

## 3. A model on disk

[Models](models.md) lists the files, how to declare them and how to name things.

- A model selects operations.  It has no parent model whose behaviour it must inherit.
- **An entity exists if any identity of the model can use it,** and is unavailable on the others, so entities do not come
  and go while the identity is read.  Rules only decide what a lamp may do now.
- **Geometry comes from the lamp's replies or the user's setting, never an advertisement.**  Its sources are the installed
  count, the light-count calibration and the number of strings times the lights on each.  An accepted count also replaces
  the physical light count where the sections are fixed; it does not change those sections.  Check a reported count against
  the factory geometry before using it.
- `runtime/status.py` decodes every model's replies into the same `Reply` and `Ack` values.

### 3.1 Identity and rules

Use these words everywhere: code, Kaitai, docs and diagnostics.

| Term | Meaning |
|---|---|
| Model | A product, named by its SKU.  One folder each. |
| Device | One user's light: one config entry and one Home Assistant device. |
| Protocol ID | Two numbers the lamp advertises, written `10/1`.  Matched whole. |
| Supported protocol IDs | The exact list a model accepts (`protocols`). |
| Name-chosen controller | One picked by the lamp's Bluetooth name, for lamps that advertise no usable ID (`name_chosen = True`). |
| Hardware and firmware version | The controller's board and the software on it.  A new board can restart its firmware numbers. |
| Wi-Fi hardware and firmware version | The Wi-Fi chip's own, read only where a rule needs them. |
| Selected identity | What `describe` receives: the listed ID, or none on a name-chosen controller, and the versions. |
| Declaration | A typed description of an operation, menu or observation. |
| Resolved product | The declarations selected for one identity, and how each is sent. |
| Product type | The vendor's catalogue number, which several SKUs can share.  A documentation hint, never a rule input. |

**Every model follows one path:** discover, admit, connect, read identity, resolve capabilities, read state, operate.

1. The protocol ID comes from the advertisement and scan response only.  The first record wins when they conflict.
   Refuse an unlisted ID at once, and a missing one when the active scan ends, unless a name-chosen controller applies.
   An advertisement without an ID keeps the one already seen while the name keeps its form.
2. Read firmware, hardware and any extra identity values after any encryption handshake.  Nothing is sent to the lamp
   except the handshake and identity reads until every required value is in.
3. Setup's first refresh makes the connect reads.  If a required one goes unanswered, it raises "not ready" and
   Home Assistant retries.  An optional read is asked once per attempt and never holds up setup.
   An unreported optional version satisfies no condition, and only one reported on this connection grants a command.
4. Identity belongs to the lamp, not the connection.  A disconnect keeps it, a restart does not, and every new connection
   reads it before a command uses it.  If the new values change what the rules give, the entry reloads.

When one combined reply carries both identity and state, resolve the identity first.  Do not add a second query.
A queued section change is built for the light count confirmed by any calibration ahead of it.
A count that was asked for is capped at the model's maximum, and becomes its normal count when zero or negative.
Such an adjusted count never confirms a calibration.

**Reads.**  `identity_reads` never depends on the rules.  `status.connect`, `status.polled` and `status.power_refresh` can.
See [status and confirmation](model-contracts.md#status-and-confirmation).

**Rules** are ordinary Python conditions in `describe`, on the protocol ID, versions and Wi-Fi versions.  Only `identify`
reads the Bluetooth name.  Compare versions with `models/versions.py`; no model does its own number handling.
A version reads as the reference reads it: its dots are dropped and the rest is one signed 32-bit number, so `1.0.25`
is 1025 and orders below `1.00.25` (10025).  1.x hardware also needs exactly seven characters in three parts.

- Keep independent decisions separate.  A section writer can be present without a page reader.
- There are no catch-alls.  Check a missing value separately from a version threshold.
- Everything that depends on identity is worked out from the lamp's `Resolved` product as it is now, never from the
  model as a whole and never kept from before setup read it.  `Product.variants` is only for discovering what some
  identity of the model can do.
- Seeing a reply does not grant the right to edit or send that effect.

## 4. Runtime responsibilities

### Bluetooth encryption limits

The lamp determines the wire format.  Changing the cipher in Home Assistant alone would prevent communication.

- **V1** uses AES-ECB for complete blocks and RC4 for the remainder.  Messages are not authenticated.
  Do not rely on it to protect sensitive data or verify who sent a command.
- **V2** uses one AES-ECB block for key derivation and AES-GCM for payloads.  The write characteristic's reported capacity
  picks the framing: single packets with 16-byte tags from 50 bytes, fragments with 12-byte tags from 20 to 49.
- A failed handshake never falls back to plain text.

### Connections and writes

| Component | Owns |
|---|---|
| `Link` | Device lookup, connecting, hold and release, notifications and encryption |
| `Identity` | The lamp's identity from advertisements and replies, and whether setup has what it needs |
| `DeviceState` | Observed and requested values, their confirmation, and the last static appearance |
| `Commands` | Turning a request into checked frames, waiting for evidence, and who last asked for a change |
| `Status` | Decoding replies with the layout the lamp chose |

- A completed write does not prove the lamp applied it.
- A subscribe or write that takes more than 10 s fails and ends the link.
- A write Bluetooth refuses while the link stays up is sent again up to three times, 0.1 s apart.  One that timed out or
  lost the link may have arrived, so it is never repeated.
- One request runs at a time, waiting up to 6 s for a write's answer or 3 s for a read's.  Answers carry no transaction ID
  but arrive in order.  A late answer is dropped, and the next request of that kind waits for it first.
- More than ten unanswered reads in a row end the link.
- When requests queue for the same control, only the latest is sent.  Cancelling withdraws only an unsent request.

**Confirmation.**  The lamp's folder names what confirms each capability: an acknowledgement, a field reply or section pages.

- A mismatch is never accepted; the evidence is read again at once.
- A report from before the final write cannot confirm it.  For an upload, the final write is the start command.
- Until confirmed, the value stays requested and `assumed_state` is shown.  If the next routine read contradicts it, the
  lamp's value wins and the request is dropped.
- An interrupted write keeps its value requested until fresh evidence resolves it, and the next poll reads all state.
- Values the lamp cannot report show `unknown`.  Unknown, unsupported and disabled are shown separately.

**Settings** change only by command, such as white balance or blank screen.  Each has a query, reply and write in the
lamp's `.ksy`, a reading named after the reply field and an intent.

- Read them when a link opens and after power changes outside the integration, not on a poll of a held link.
- A write changes only what it names.  Fill the rest from the last reported value.  The lamp's starting value applies only
  to one never reported.
- The lamp accepting a setting confirms it.  A mode that carries settings is confirmed by its mode reply.
- Every step of a request is built before any is sent, so a refusal sends nothing.
- How a register is shown does not affect how it is read or written.

**Parts** are physically separate lights of one lamp, such as a panel and a ring.  Home Assistant shows one device with
the main light and a light for each part.

- A part is on while the lamp and the part are both on.  Turning it on switches the lamp on where needed.
- A request the part cannot take is refused before anything is sent.
- Light services act on the whole device, once however many of its lights a call targets.  Sections are never entities.
- On separately switched heads, enabling one wakes the lamp without a master command.  Any known on means the lamp is on;
  off requires every head to be known off.

**Section colour.**  Confirmation compares a request with the fields in the reply.  Everything else uses the appearance
`DeviceState` works out from those fields with the lamp's [section colour policy](model-contracts.md#status-and-confirmation).
An RGB calculated from Kelvin is not a reported RGB and cannot confirm an RGB write.

**Static appearance** comes from an observed reply, an acknowledged write, or section pages read while an effect runs
where the lamp declares that.  A disconnect keeps it.  It holds only what this identity can be told.
**Effect off** restores it without changing power, and is refused before sending anything where the identity has no static
colour write.  Effect off with a colour sends only the colour.

**Mode changes.**  A request describes what the user wants to change, not every field the lamp needs.  The runtime reads
what the layout needs, resolves a complete target or refuses, then checks the result.
Movie and Game share Video settings, so switching source keeps them; a saved profile applies its explicit choices.
A missing or malformed reply is not evidence of a state.  Connection and refresh never start a mode.

**Saved effects and Live.**  The device cache records the last thing applied, not proof that it is still playing.  A mode
reply confirms the number, not the design behind it.  A new request, conflicting report, reconnect or restart breaks the
link to the saved design, and unidentified playback shows External Edit.
Live needs power on.  Turning it off stops previews without changing the draft or the lamp.  Undo edits the draft, Save
stores it and Apply changes the lamp.  A newer Apply or light command takes over from Live.

## 5. Effect Studio

Studio owns only what Home Assistant cannot provide: painting, authoring, uploading, and customising the starting values
of a mode or scene.  Everything else goes through entities and services.  The runtime applies and refuses requests, for
Studio exactly as for the light, and `apply_custom_effect` reports `applied` only once the effect starts.
A refusal, a missing reply and a finished request without confirmation are different outcomes.

### 5.1 What Studio knows about a lamp

Studio knows features, never models.  The SKU reaches the panel only as a label.  The panel has one screen per feature, and
no table, file, editor or test names a model.  The integration describes each light from its resolved product, so a feature
an identity lacks is never offered.

**One owner for each fact.**  The lamp's folder states every style, limit, starting value and label, even where other lamps
match.  Shared code draws and checks what the lamp declares.  The panel uses the ranges it is sent to set up its controls,
and the integration validates every draft with the same compile that runs on Apply.
Studio offers what the reference offers that lamp, and more only where the [agent rules](../AGENTS.md#models-and-shared-code) allow it.

**What can be edited in a scene.**  The scene says what there is to edit, and the lamp says how far.

| Scene | What is sent | Editable |
|---|---|---|
| Built-in | Only its number: the look is stored in the lamp | Nothing but a speed or direction it offers |
| Scripted, colours | A list of colours and steps | Its colours |
| Scripted, layers | Layers with colours, area and movement | Its layers and their colours |

The kind comes from the scene's own data and what the reference sends to that identity, so one scene can be scripted on one
lamp and built-in on another.  A scripted scene we cannot edit is called that, never built-in.  Without a stated limit,
Studio does not offer the edit.  A colour limit is the most colours in any such scene the reference sends to that identity,
not the most the message can hold.

**Each effect operation is a separate fact:** playing a scene, editing one, and uploading a painted, palette, combined
palette or layered effect.  Each has its own rules, upload route and start code.  A model can take one without another.
`Resolved.effects` maps each uploaded kind to its `EffectRoute`: the transfer, what starts it, and its start code or slot
range.  An upload travels only in a transfer one of the lamp's routes declares; A3 also carries scenes and music.
Add another framing with the first model that needs it.

**Content kinds are named for their shape,** such as `painted`, `layered` or `scene_palette`, and no stored content names a
model.  A lamp's scenes come from its own `scenes.json`.  A new editor or control is added with the first model that needs it.

**Permissions.**  `read` on the primary light lets a user view Studio and `control` lets them operate that light.  Only
administrators change the shared library, defaults and configuration.
The panel path `ha-govee-led-ble/editor/<entry_id>` stays stable.

## 6. Polling and other decisions

- **Release** is the default.  It connects every 30 s, reads identity, state and settings, then frees the connection.
- **Hold** keeps the connection open.  By default it reads power every 2 s, brightness and mode every 15 s, and section
  pages every 60 s.  The power read keeps the link active.  The extra reads let Home Assistant follow a wired remote.
- State reads yield to queued requests between exchanges; identity reads never do.  A write in progress is not interrupted.
- **Availability:** setup needs a successful check.  Afterwards a check that cannot reach the lamp is skipped and the
  entities keep their last state.  A lamp Home Assistant can see stays available, because Home Assistant sends no commands
  to an unavailable entity.  Only an identity conflict makes it unavailable.
- **Bluetooth norms** ([Home Assistant](https://contributors.home-assistant.io/core/integrations/bluetooth/),
  [ESPHome proxy](https://esphome.io/components/bluetooth_proxy/)): never start our own scanner; look the device up with
  `async_ble_device_from_address(..., connectable=True)`; do not reuse a `BleakClient`; connect through
  `bleak-retry-connector` with a timeout of at least 10 s.  A held connection uses one of a proxy's few slots.
