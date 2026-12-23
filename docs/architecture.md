# Architecture

## 1. Principles

**What this project is.** A bridge between Govee lights and Home Assistant.  The reference is the authority on what a
light can do and how to talk to it.  Home Assistant is the authority on how a light is found, represented and
controlled.  Match the reference's protocol and behaviour, not its interface.  A different Home Assistant
control does not justify a different device outcome.  [Deviations require approval](models.md#approval-boundaries).

**What adding a model should take.** Its Kaitai records, a small typed Python declaration, and tests for whatever it
does not share.  Bluetooth, Home Assistant entities and Studio are common code and need no change for an ordinary
model.  If one does, either the light does something new or the common code is wrong.

**Three responsibilities in the code.** Kaitai describes the wire.  The model maps integration operations to that
wire and replies back to integration state.  The integration executes the map; it does not interpret the product.

| Owner | Decides | Does not decide |
|---|---|---|
| [Kaitai](../custom_components/ha_govee_led_ble/protocol/blocks/) and each SKU's `.ksy` | Message boundaries, fields, signedness, discriminators and valid write layouts | Which controller is present or which features to offer |
| Each model's `__init__.py` | How to identify the lamp, its capabilities, geometry, writers, converters, reply meanings and confirmation requirements | How to manage a connection, queue a request or publish HA state |
| [Integration](../custom_components/ha_govee_led_ble/runtime/) | Collect observations, apply the declared rules, execute transactions and reconcile requests with replies | SKU-specific branches, byte offsets or product defaults |

For example, [H617A](../custom_components/ha_govee_led_ble/models/h617a/__init__.py) declares its protocol IDs,
15 sections, shared capabilities and writable `KelvinRange(2000, 9000)`.  The schema describes the temperature field.
The range limits the picker and writes, not what the lamp may report.  Studio and HA consume the same resolved
capabilities; neither reconstructs them from a protocol ID, a packet layout or a similar product.

**How we establish correctness.** Review these four questions separately from the three code responsibilities.

| Responsibility | Question | Check against |
|---|---|---|
| Reference | What can this device identity do, and under what conditions? | Reachable operations and refusals, reconciled with [lamp evidence](evidence.md#reference-code-that-counts). |
| Kaitai | How are commands, queries and replies represented? | Compare schemas, writers and decoded fields with the reference for that operation. |
| Integration | When should we offer, send, refuse or confirm an operation? | Compare model rules, sequencing, failure handling and reported state with the reference. |
| Studio | Can users author and apply what the integration supports? | Check editors, saved content and Live against the integration contract, not a copy of the reference interface. |

A valid frame does not prove that a lamp accepts it in this mode or that an upload started playback.
The reference informs both protocol and behaviour.  Studio consumes those decisions through the integration.
Tests preserve independently established expectations; they do not establish device behaviour.

1. Use Home Assistant (HA) for Bluetooth discovery and proxies, entities, state restore, setup retries, polling,
   colour-temperature bounds and versioned storage. The integration handles what is specific to Govee lights.
2. Kaitai schemas define message layouts: one `.ksy` per SKU, holding every message that lamp takes and sends.
   The integration checks every outgoing frame against the model's schema before sending it.
   [What is common and what belongs to a model](#what-is-common-and-what-belongs-to-a-model) decides what may be shared.
3. A model declares, and holds code only for an ability of its own. Its `Model` declaration grants capabilities.
   The model chooses which presets it offers, their order, editor limits and activation route.
   Shared code performs operations such as building a layer pattern. Sharing a pattern does not share a menu.
   Generalise the capability, not the wire format. Two lamps can share a power intent and confirmation pipeline
   without sharing a command number. Where formats differ, let each model select a named writer and reply layout.
   Keep SKU branches out of shared code.
   Extend the vocabulary for a demonstrated difference, not a hypothetical one. Represent a distinct operation
   explicitly rather than approximating it with an unrelated capability.
4. Show a requested value as unconfirmed until the lamp provides the evidence the model requires (§4).
   A timer never confirms a write.
5. Use the layer boundaries in §2 and the terms in §3.1 across code, tests, docs and agent instructions.
6. Use [compatibility](compatibility.md) to assess upgrade impact, not to preserve incorrect behaviour
   or add legacy handling to normal readers.  Only the temporary `migration/` setup bridge may convert
   pre-9 profiles.  Remove it and its setup call together once the upgrade window closes.

### What is common and what belongs to a model

A model is a contract: what the lamp can do, how each ability works and which versions it applies to.
Changing one model must not change another, even where two are identical today.

| Common | The model's own |
|---|---|
| Bluetooth, framing, checksum, encryption and splitting uploads | Every message it sends or reads, and what each field means |
| Connection, scheduling, confirmation and state | Which modes it has and how it treats an unknown one |
| Values with no meaning of their own, such as RGB, and plain arithmetic | Limits, defaults, presets and version rules |
| Home Assistant entities and Studio | Code for an ability no other lamp has |

**Sharing.** Share only what is common across the models by its nature.  Two lamps being alike is not enough, and
there are no families: a look-alike can still read one byte differently.  When in doubt, repeat it in the model.
A change to common code must be right for every model using it, with evidence for each.

**Extension files.** Most models need only `__init__.py` and the `.ksy`.  A special ability gets a file named after it,
such as `video.py`.  It imports only `models`, `protocol` and its own files, never another model, Home Assistant or
Bluetooth, and holds no state.

**Commands and replies are different messages,** even where their bytes match.  A model's `.ksy` has a type for each.

| | Command | Reply |
|---|---|---|
| Purpose | Stop us sending something wrong | Learn what the lamp says |
| What may refuse it | Structure, and any value the reference never sends | Only what tells one message from another |
| Values | What a user asks for is limited where they ask | Read [as the reference reads them](evidence.md#how-the-reference-reads-a-value) |

When the reference repeats a reported value in a later command, so do we, unchanged.  That field carries no limit in the
command, and the user's limit applies to what they ask for.  [One test](../tests/models/test_replies.py) checks every model.

**What `protocol/blocks/` is for.** Shared writers build most messages, and each block is the layout one of them fills in.
Blocks also name the numbers, such as `music_mode::rhythm`.  A model picks a writer, and its own `.ksy` then has to accept
the result, so changing a block cannot quietly change what a lamp is sent.  If a lamp needs different bytes, change its
`.ksy` and give it a writer that produces them: another shared one, or one in its extension file.
Beyond the frame and upload wrappers and RGB, a model uses a block's types only when it is the one lamp that has them.

A model's types only read, which keeps the generated code small.  A model that builds messages from its own types says so
with `-builds-messages: true` under `meta`.

**Unexpected messages.** A light that sends something its `.ksy` does not cover stays available; only the affected value is
unknown.  A colour-mode reply it cannot read still answers the read, with the mode unknown: it replaces the mode shown,
confirms no write and is never saved as a static colour for automatic recovery.  An explicit `effect: off` can still
restore a complete static appearance reported separately by the lamp.
[`runtime/unexpected.py`](../custom_components/ha_govee_led_ble/runtime/unexpected.py) sorts what arrived:

| What arrived | Diagnostics | Repair notice |
|---|---|---|
| A mode the model does not describe, or a message it describes but cannot read | Yes | Once seen on two connections |
| A message the model does not describe, such as a timer set in the reference | Yes | No |
| A damaged frame | Yes | No |

There is one notice per light, listing everything found and linking to a filled-in report.  It goes away once those messages
can be read, and an ignored notice stays ignored.  Record the kind of message and never its bytes.
Declare reply types independently of sent modes.  A write neither requires nor establishes a matching observation.
The shared list of mode numbers only names them.  A model reads a mode only if its own `.ksy` gives it a reply type.

## 2. Layers

Paths are relative to `custom_components/ha_govee_led_ble/` unless they start with `tests/` or `frontend/`.
Name files for what they contain and model folders and files for their model.
Imports only point downward; `tests/test_layers.py` checks that integration subpackages import only the layers below them.

| Layer | Package | Owns | Must not know |
|---|---|---|---|
| HA | integration root (`light.py`, `config_flow.py`, `__init__.py`, …) and `studio/` | Entities, services, config flow, diagnostics; Studio sessions, storage, WebSocket, panel and editor contracts | Bytes, SKUs |
| Effects | `effects/` | Effect model, templates and scene content compiled to Runtime intents; reads catalogues from Models | HA, connection |
| Runtime | `runtime/` | Connection, identity, device state, command execution, status decoding | HA entity classes, SKU literals (it receives a resolved model object) |
| Models | `models/<sku>/` + `models/` vocabulary | Per-SKU schema, supported protocol IDs, rules, mapping, scene and Studio catalogues (a model may name another model's folder for its scenes) | Runtime state |
| Protocol | `protocol/`: `blocks/` (shared Kaitai), `writers/`, `generated/` (build output), framing, advertisements | Bytes on the wire | Everything above |

HA requires platform modules at the integration root, so the HA layer stays there rather than in a sub-package.

**Where a shared change lives:**

- **Wire layouts, writers and scales:** `protocol/blocks/*.ksy`, `protocol/writers/`, `protocol/converters.py`; one frame's header, checksum and schema guard in `protocol/frame.py`; multi-frame uploads in `protocol/transport.py`.
- **Model declarations:** `models/vocab.py` defines `Model` and typed rule outcomes.  `models/rules.py` resolves them.  `tests/models/check.py` checks each model.
- **Connection, identity and state:** `runtime/link.py`, `identity.py`, `state.py`, `device.py`.
- **Command planning and execution:** `runtime/intents/` builds frames, `operations.py` defines expected results,
  `commands.py` coordinates operations, `policy.py` holds command decisions, `exchange.py` correlates writes and replies, and `status.py` decodes replies.
- **Studio:** `studio/saved.py` manages saved effects, `device.py` builds device views and `live.py` owns preview sessions.
- **Effect compilation and model-derived templates:** `effects/`; category mapping lives with effect names in `effect_names.py`.
- **Entities, services and translations:** the platform modules and `services.py` at the integration root, plus `strings.json` and `translations/en.json` for each new `Part`, register entity, service or error key.

## 3. A model on disk

```
protocol/blocks/               # shared Kaitai, neutral names (never a SKU name); writers in protocol/writers/
  standard_commands.ksy  standard_queries.ksy  effect_bodies.ksy  upload.ksy  advertisement.ksy  …
models/
  h617a/
    h617a.ksy                  # every message this lamp takes and sends
    __init__.py                # product facts + protocol IDs + rules + capability mapping (typed Python, §3.1)
    …                          # the files a model has, and the evidence each needs: docs/models.md
```

- **How a lamp is identified and what it may do** is §3.1.
- **Model files are typed Python data** (smaller than YAML, fails at import with file and line, and needs no
  loader). Select sets and routes by domain: `capabilities.segmented_rgbic`, `effects.editor_routes`,
  `status.connection_reads` and `scenes.operations_with_layered_format_zero`.  Keep geometry, music and layered presets
  in their respective modules.  A layered preset chooses the appearance; the schema defines the layout.
  `tests/models/check.py` validates every model (Kaitai paths exist, params allowed per axis). Axis parameters are typed
  per axis, not free dicts.
- **How a capability becomes bytes:** each block has one Python writer (`protocol/writers/`).
  The model maps a capability to a writer and converter. Every outgoing command, query and upload frame is parsed back
  with the SKU's own root schema before sending, and refused if it doesn't parse. The schema's `write` type guards
  what we send, with no per-model admission code. Its `notify` type only describes what the lamp sends.
- **Entity existence uses the model-wide union of capabilities**, never the current rules' outcome, so entities don't flap
  with identity timing (#373, #569). Rules (§3.1) only
  decide what a lamp may do now.
- **Sources and geometry are first-class mapping facts:** independent light sources (the H60A6 ring and panel), and
  the geometry sources a model declares: the installed `aa 40` count, `Control.LIGHT_COUNT` calibration and
  configured strings. Where the lamp reads the user's configured strings via `aa 0f`, that count times the lights
  per string gives the light count used to resolve the section layout. Geometry never comes from an advertisement
  (#548, #560).
  An accepted installed count also replaces the physical light count when logical sections are fixed; it does not
  change those sections. Runtime validates it against the raw Model's factory geometry after ordinary Rules,
  before installed-count substitution. Recipes and effect compilation consume the resolved count.
- **A different write is a different writer.** A lamp that writes a value another way gets its own, never a byte rewrite of another lamp's frame.
- **Capabilities are explicit facts** in the mapping.
- **One status shape.** `runtime/status.py` decodes replies into `Reply` and `Ack` values, the same for every model.
- **Converters** are shared (`brightness_percent`, `BrightnessRegister(20, 254)`, `KelvinRange(low, high)`).
  A model picks one and supplies its parameters where needed. A new converter goes into the shared set, not into a model.

### 3.1 Identity and rules

**Terms.** Use these words everywhere: code, Kaitai, docs and diagnostics.

| Term | Meaning |
|---|---|
| Model | A product, named by its SKU. One folder per SKU; no assumed overlap between SKUs. |
| Device | One user's light in Home Assistant: one config entry, one HA device. Users think only in models ("my H617A"); anything about one device is shown on that device, never as a separate edition of the model. |
| Product type | The vendor's catalogue number for a product (H617A 73, H618A 74, H6199 24). Several SKUs can share one. Docs only: nothing reads it from the lamp. |
| Protocol ID | Two numbers the lamp reports, written `10/1`: the **protocol type** and the **protocol code**. Their separate meanings are not established, so a list of supported IDs is matched whole. |
| Supported protocol IDs | The exact list a model accepts. Whether a lamp can operate without a reported ID is model-specific. The reference keys its lists by product type and sometimes accepts ranges; an exact per-model list is a deliberate choice. |
| Hardware version | The controller's chip and board, fixed at the factory. First number: chip family. Second: chip model. The third number's meaning is unproven. |
| Firmware version | The software on that chip. Numbering is per chip, so a new chip can start again at `1.00.xx` (H618A on chip `3.08`). |
| Wi-Fi hardware / firmware version | The Wi-Fi chip's own versions, reported by models with one (H6199, queries `0x20` and `0x21`). Part of identity where a model reads them: the H6199's video settings depend on them, as in the reference. |
| Observation | What this lamp advertised or returned in a reply.  An entry fallback is configuration, not an observation. |
| Identity policy | `Model.identity`: the accepted names and IDs, required and optional reads, fallbacks and selection rules.  Fixed before any capability rule runs. |
| Selected identity | The inputs to the model's rules.  Keep the ID supplied by the lamp or configuration distinct from the effective ID used for rules.  Neither is a universal controller generation. |
| Rule | A model setting that depends on identity, written as data. |
| Facet | One thing a rule can set: a whole setting, a field (`scenes.scene_formats`), a mapping entry, or a set member (`capabilities.segment_brightness`). |

Retired: **revision**, **partition**, **variant** (as an identity), **pact**, **goods type**, **profile**, **grammar**, and
the group names `modern`, `hw102`, `legacy` and `pending`.

**Cover a model completely.** Supporting a model means supporting every protocol ID the
reference lists for it and every feature its lamps have. A feature is on for all of the model's lamps unless a rule
backed by evidence says otherwise, and a rule limits only on factors that actually matter: if firmware does not
matter, nothing waits or blocks on firmware. Models with `require_listed_protocol_id` refuse unlisted
pairs before rule resolution, and before connecting when the pair comes from an advertisement.
When combined with `require_named_protocol_id`, only the designated advertised name route needs a pair;
an original name can still select the controller without one.
Otherwise a missing pair is also refused.

**Unlisted protocol IDs.** For other models, when a lamp explicitly reports one unlisted ID, apply the rules
for the highest listed type, then highest code, and report the unlisted ID.  This deliberately favours
continuity where the reference would ask the user to update.  It does not establish compatibility.
Keep the reported ID and an `unlisted_protocol_id` flag in diagnostics.  After setup, a persistent HA repair
names both IDs and links to a report with the model, both IDs, firmware and hardware.  Clear it when setup
recognises the ID or the entry is removed.
Never list an ID solely because this policy allowed a command.
Where the reference runs an unlisted ID as the original controller (H6159), `unlisted_protocol_id_is_original`
resolves it as no ID.  Where the reference sends only IDs below a threshold to the original controller (H6138,
H6139: type or code below 10/1), `original_controller_below` resolves those as no ID and leaves IDs above the
listed ones on the newest rules.  The reported ID stays in diagnostics; no repair is raised.

**One path for every model:**

**Discover → admit → connect → read identity → resolve capabilities → read state → operate.**
The declaration is enough to recognise and query the lamp.  It is not permission to operate it.
When a single combined reply supplies both identity and state, resolve its identity before interpreting dependent fields.
Do not add a second query, delay or separate Bluetooth stack to reproduce these logical steps.

1. Learn the identity from the sources the model declares. Most protocol IDs come from advertisements.
   Models that declare `Read.PROTOCOL_ID` take the pair from its reply on the current connection instead.
   The integration registers every lamp for HA's active scanning, which lets capable scanners request a scan
   response. The user's proxy settings still apply. Read firmware, hardware and any extra identity values
   on connection, after any encryption handshake.
2. Check it. Two different protocol IDs at once are a conflict: refuse and log it.
   Wait for required identity information.  An incomplete advertisement does not erase a known ID.
   If the model permits operation without an ID, only conditions that do not test it can match.
3. Only then is the device ready. Readiness uses HA's own mechanism: setup's first refresh makes the model's
   connect reads, and if a required one goes unanswered it raises "not ready", so HA retries setup and shows why.
   More than ten consecutive unanswered queries end the link. A required [opcode reply](model-contracts.md#status-and-confirmation)
   can answer a hardware read without replacing the last known version. An optional read
   is asked once per attempt, at connect, on a poll and when confirming a write, and never holds setup or
   unconditional video writes. The Wi-Fi versions are optional, and so is every setting except blending: an
   unanswered one keeps its last value or stays unknown, and a held link asks once more at the end of that pass.
   H6199 requires only identity and power, so its brightness, mode, segment and blending replies are optional too.
   Only Wi-Fi versions reported on the current connection can grant version-dependent commands. A write whose confirmation reads end
   the link stays requested until a new connection reads it. Identity traffic itself (handshake and identity
   queries) is always allowed. Identity is not stored across restarts (wait for HA readiness, never jump the gun).
4. Identity belongs to the lamp, not the connection (after hardware showed the cost). A disconnect never clears
   it. Every new connection reads it before a command can use it. An installed count that was asked for uses the
   model's maximum when above it and the model's normal count when zero or negative; such an adjusted count
   never confirms a calibration. An unasked report outside those limits is ignored. A queued mask is built under
   the device lock for the geometry confirmed by any calibration ahead of it, even on a held link. A firmware
   update reboots the lamp, which ends the link. A connection that dies during the identity reads keeps the last
   known values until the next connection reads them again. If the new identity changes what the rules give, or
   the lamp reports a different protocol ID from the one first seen, the entry reloads, as HA does when a
   device's capabilities change.

**Identity is complete before any action (a deliberate return to the reference).** The
reference reads in two places. Adding a lamp reads its versions only (firmware, hardware, then a model's extras such
as the H6199's Wi-Fi versions) and keeps them with the account. Opening its control page sets the lamp's clock, then
reads the state in that device's own order (an H6199 reads brightness and gradual before power), using the stored
versions until the lamp reports them again; the page is ready after the mode reply. At add time a missing firmware or
hardware reply fails the connection; only the Wi-Fi versions (and the Wi-Fi MAC) may go unanswered.
We wait for firmware, hardware and any other required identity read. If a rule tests the protocol ID and
the model does not query it, we also wait for an advertisement, whether or not it contains an ID.
An unreported optional version satisfies no condition;
if a later reply changes the rule outcomes, the entry reloads. Rules may change status reads but not identity reads
or the retained palette read.

**A model's reads.** Keep the fixed identity plan separate from the state it selects:

- `identity.reads`: firmware and hardware by default, plus any required or optional identity queries.
  A model using `status.bulk_connect` instead declares `reads=()` and gets identity in that combined reply.
- `status.connect`: initial state, usually power, brightness, mode and segment pages.  Rules can change these reads,
  not the queries needed to select them.  We do not set the clock because we offer no timers.
- `status.polled`: which values a held connection asks for again and on which schedule (§6).
  `reread_on` names events that repeat the state and settings reads, currently power changing outside the integration.
  Lamp reports and the confirmation reads in `Model.confirm` also keep values current.

**Worked out from the identity as it is now.** Anything that depends on a lamp's identity (its
Studio categories, the features and effects it offers, the route an effect starts by and what Studio then expects to
see) is worked out from that lamp's resolved identity, never from the model as declared and never kept from before
setup read it. While the entry is loaded, rule and protocol-ID changes reload the entry; a light-count change updates
the resolved geometry in place without dropping a held connection.
`any_identity(model)` returns `ModelAvailability`, the union across rule outcomes for entity creation, setup
options and Studio registration.  It has no writers.  A feature in that union need not work on this lamp.
Use the resolved `Model` for entity availability, Studio's device catalogue, validation and transmission.
Keep `Capability` for light operations, `Control` for settings and `EffectKind` for effect routes.
Seeing a reply is not by itself a grant to edit or send the corresponding effect.

Diagnostics and the setup retry message name the missing value and its source. The protocol
ID is checked again on every connection. An advertisement without a protocol ID (no manufacturer data, broadcast
version 0, or no magic) normally preserves one already seen.  A complete original-controller name on H6159 or H6182
explicitly selects the original profile and clears any earlier ID, even if the advertisement carries a pair.
An incomplete or unrecognised name cannot change this selection.  A complete `GBK_` name with a suffix
and protocol ID selects the advertised controller again.  A lamp without an ID matches only cases that do not test it.
The first protocol ID a lamp reports is recorded; the entry reloads only if the settings it resolves, or a protocol ID seen before, change. Only `x.yy.zz` versions parse; anything else leaves that value unknown.

**Rules are data, not code.** Any model setting may vary with identity: how the lamp speaks (a status layout, a write
format) as well as which features it has. A rule is an ordered list of cases, each a condition and an outcome, ending
in a written "otherwise". For example, H618A segment read-back: protocol 3/1 on hardware 3.00.00 or later gets
four per page (a labelled deviation); otherwise three per page.

**One rule per reference check.** A rule mirrors exactly one check and names it, because the
reference sometimes has several different checks for one feature. A rule gives only the facets that check decides. One check may
decide several facets (the H6199's command language decides its writers, music and status). No two rules give the
same facet, so rules never conflict and their order does not matter. A value that follows from another is worked out,
never stated: where an identity does not read its section pages, its section writes are confirmed by acknowledgement.
Whatever must cover every identity (entities, effect names, the checker) resolves the model for sample identities
(each version a rule names, the one just above an exact one, the lowest, an optional version unreported, every
listed protocol ID and none), the checker cannot tell which combinations a lamp can report. The checker flags a rule whose facets change
independently across its cases: that is two checks welded into one.

Palette admission keeps three decisions separate: hardware selects the family roster and fixed or gated policy,
firmware supplies admission for gated families, and protocol selects the existing single and combined routes.
After every rule, model building resolves the flags and may remove an unsupported opted-in combined route.
It never adds a route or inherits a transfer; the [palette data contract](model-contracts.md#model-structure-and-reusable-features)
owns the sentinel, admission set and validation bounds.

The conditions a rule may use are:

- protocol ID is one of a list;
- firmware or hardware is at least a value;
- hardware is below a value: with "at least", one hardware range (the H6199's chip family 3 except chip model 4 is two
  ranges), so no rule needs chip families or models as separate values;
- firmware or hardware is exactly one of a list;
- the Wi-Fi firmware is at least a value;
- the Wi-Fi hardware is at least a value, or exactly one of a list.

Conditions inside one alternative must all hold. A rule may list alternatives, and any one passing is enough.
Versions compare part by part as numbers, the way the reference behaviour compares them, including across chip
families. One shared helper (`models/versions.py`) parses versions; no model does its own number handling.

`Pacing` sets model defaults for timeouts, polling and connection release before identity is known.
Keep waits specific to the operation, such as identity reads or [A3 uploads](known-problems.md#hardware-evidence-and-limits).

**No catch-alls.** A rule's "otherwise" is a written outcome for one setting.  Resolve identity before applying rules.

**Deliberate deviations are labelled.** Where a real lamp contradicts the reference behaviour, the rule says so and
points to the evidence. Example: an H618A on protocol 3/1 with hardware 3.08.01 and firmware 1.00.11 gives complete
read-back although its firmware number is below the threshold (the rule follows hardware 3.00.00 or later). Copying a reference quirk is also a recorded decision,
not an accident.

**Names say what a thing is**: "scene format 1", "segment read-back", never "modern" or "legacy".

**Kaitai.** Where layouts differ, the model's `.ksy` describes each one, and a rule chooses which applies, passed in
as a parameter where a type takes one. Conversions Kaitai cannot describe, such as fitting an authored effect to the
installed light count, are named after what they do and driven by the model's data, never by a firmware number in
shared code.

**Examples.**

| Model | Supported protocol IDs | Rules |
|---|---|---|
| H617A | 10/1 | Scene format 1: firmware ≥ 1.06.00 and hardware ≥ 1.00.03. |
| H618A | 2/1, 3/1 | Segment read-back: the two cases above. Scene format 1: firmware ≥ 1.06.00 and hardware ≥ 1.00.02, or 3/1 on hardware ≥ 3.00.00 (observed on hardware 3.08.01, firmware 1.00.11). |
| H6199 | 1/1, 2/1, 3/1, 4/1 | Writers: 1/1 uses its own brightness, colour, music and DIY upload writers. Each reference check has its own rule (scene uploads and video sound effects, relative brightness and blank screen, white balance, camera controls, DreamView and group brightness), using protocol ID, hardware ranges and firmware. |
**Product type** stays a documentation hint about which SKUs may behave alike. It is never a rule input.
Bluetooth-name and handshake-marker rule conditions are [not built](known-problems.md#unbuilt-features-and-known-defects).

## 4. Runtime responsibilities

Entities subscribe to a `DataUpdateCoordinator`. HA selects the Bluetooth adapter or proxy and manages connection slots.
The integration uses characteristics from the connected lamp's light service. A write returning does not confirm the lamp applied it.
A subscribe or write that takes more than 10 s fails and ends the link; the reference allows 0.8 s, too short for a
Bluetooth proxy.  A write Bluetooth refuses while the link stays up, other than for a stale service cache, sends the
same packet again as the reference does: up to three more times, 0.1 s apart.  A write that timed out or lost the link
may have arrived, so it is never repeated.
V2 selects framing from the write characteristic's reported capacity, not a private adapter API.
At 50 bytes or more it uses single packets with 16-byte tags. At 20 to 49 bytes it uses fragments with 12-byte tags.
Capacity is a hint, not proof of delivery. A failed handshake never falls back to plaintext.

| Component | Owns |
|---|---|
| `Link` | HA Bluetooth device lookup, `bleak-retry-connector`, hold/release, notify subscription, versioned session encryption (`v1` and `v2`, chosen as the reference does from characteristic `2b12` and the encryption flag last advertised) |
| `Identity` | Gathering the lamp's identity (§3.1) from advertisements and replies; whether the values setup needs are in |
| `DeviceState` | Per-field `observed` and `requested` values with confirmation status; last observed static baseline |
| `Commands` | Turns a request into validated frames and waits for the required evidence. When requests queue for the same control, only the latest is sent. Tracks who last requested a change so a newer Apply or light command can take over from Live. Reads back other values the write may have changed, and reports whether the lamp confirmed the requested values. |
| `Status` | Decodes notifications and replies with the status layout the model's rules choose into replies that `DeviceState` applies |
| `Effects` (runtime side) | Uploads run through `Commands` as intents that `effects/` compiles; effect readback where the device supports it |
| `Recovery` (inside `Commands`) | Only what HA does not already do: re-subscribe after reconnect, read identity before the waiting command is built and state after it is sent. It never infers state. A disconnect ends only the waits for replies; identity and state belong to the lamp. A held link the lamp ends is reconnected through the routine refresh |

Confirmation rule: the mapping declares, per capability, what confirms it: an ACK, a field reply or segment pages.
A mismatch is never accepted: the evidence is read again at once. An ACK or `aa 05` echo does not
confirm segment Kelvin (#429, #476, #548). Write-only capabilities are confirmed by a delivered, acknowledged write.
Reports update observations immediately, but a report before the final write cannot confirm it.
For an uploaded effect, that means activation, not an upload fragment.  For an ACK-confirmed command, the ACK supersedes earlier observations.
A routine refresh cannot discard a queued or running request.  If the command lacks confirmation, only the latest eligible report since the write can resolve it.
Until confirmation, the value stays requested and `assumed_state` is shown. Nothing is confirmed after N seconds. If
the next routine read still contradicts the request, the lamp's value wins and the request is dropped, never marked
confirmed: something else changed the lamp, or it refused.
Correlation rule, as the reference does it: one request at a time, each waiting up to 6 s for a write's answer or
3 s for a read's (`Pacing.reply`, `Pacing.read`).  Answers carry no transaction ID but arrive in order, so a request
owns the next answer of its kind.  An answer that comes after its request stopped waiting is dropped, and the next
request of that kind waits for it first.  A missing answer fails or leaves unconfirmed only its own request; only more
than ten unanswered reads in a row end the link.  A failed attempt that may have reached the lamp makes the next poll read all state.
Cancelling an unsent queued request withdraws only its current generation, never a newer request.
An interrupted mutating transport attempt keeps its value requested and unconfirmed until fresh lamp evidence resolves it.
Identity and other read attempts do not count as attempted mutations.
Fields the device cannot report show `unknown`.

Further rules for runtime and entities: unknown, unsupported and explicitly disabled are shown separately; Kelvin uses
HA's native temperature mode and bounds, normalised to the lamp's effective range; ordinary controls never depend on
optional features; wrappers keep the classification of a failure (connection failure, rejection, programming error).

**Settings** (as the reference has them). A setting is a lamp value
that changes only by command, such as white balance, blank screen or a camera register. Each is one building block:
a query, reply and write in the model's `.ksy`, a `Read` named after the reply field, and an intent. The rules say which
settings an identity has (`Model.setting_reads`).

A one-value setting is a `Register` (gradual, strip direction, camera position), written with `SetRegister` and
read back by its own query. A register is independent of how it is shown: H6199's camera gradient select and a
strip's gradual switch (`Model.controls`) both write the gradual register, and neither brings the other. A
register's entity exists while any identity of the model shows it, and is unavailable on one that does not.

- **When to read:** when a link opens, and after the routine poll sees power change outside the integration (a
  remote, the lamp's button, a schedule). The routine poll never reads settings.
- **How to write:** fill everything the intent leaves open from the last reported value (`intents.complete`), so a
  write changes only what it names. The model's default applies only to a value never reported.
- **What confirms a write:** the lamp accepting it, as the reference takes it. A mode that carries settings is
  confirmed by its mode reply, which also reports those settings.
- **Several settings at once:** an intent splits into steps (`intents.steps`), each sent with its own evidence.
  Every step is built before anything is sent, so a refusal sends nothing.

**Parts** (as the reference shows a lamp built from separate lights: one device, a control block per
part). A **part** is a physically separate light of one lamp, such as a panel and a ring, or two bars. The model lists
its parts (`Model.parts`); each names its segments of the lamp, its number in the part enable command and the light
status report, and what its light takes (colour, Kelvin, and brightness of its own segments or of the whole lamp).
Home Assistant shows one device with the main light and one light per part (`{addr}_{key}`, translation key `key`),
as integrations with segmented lamps do. A part's light is on while the lamp and the part are both on; turning it on
switches the lamp on where needed and enables the part; colour and brightness go to its segments. A request the part
cannot take is refused before anything is sent. Every part some identity has is an entity, unavailable on the others;
each also keeps its hidden `{addr}_{key}_enabled` switch, which writes the same enable flag. Light services act on the
whole device from any of its lights, once per device however many of them a call targets. Segments stay inside a
light: they are never entities.

On indexed heads, enabling a head wakes the lamp without a separate master command, which would enable all heads.
A successful head acknowledgement updates master power from the heads: any known on means on, but off requires every head to be known off.
An acknowledged master switch sets all heads together.  Later reports replace those inferred values.

**Section colour** has two consumers.  Confirmation compares a request with the fields in the reply.
Home Assistant, Studio and static restoration use the appearance that `DeviceState` reconciles from those fields.
For example, a page can report a new brightness while the previous colour still applies.
The model's [section colour policy](model-contracts.md#status-and-confirmation) decides which colour to use.
A tint calculated from Kelvin is not a reported RGB value and cannot confirm an RGB write.

**Static baseline** is owned by `DeviceState` with three sources: an
observed reply, a delivered-and-acknowledged write, or a declared cold read of the retained palette while an effect
runs (`retained_palette_readback` capability). A disconnect keeps it: the reads after a new connection correct it,
and a release we chose is no different from one the lamp chose. One code path, not spread across admission, attach
and reload. It holds only what this identity can be told: section colours where it takes them,
else its one colour; section levels only where it takes section brightness; part flags only once the lamp has
reported them.

**Effect off** restores the static appearance without changing power. Leaving an effect for the static appearance is refused before
anything is sent where the identity has no static colour write, and is confirmed by the mode read reporting static.
Effect off with a colour sends only the colour, which leaves the effect itself. Every request a call makes is checked
before any is sent, so a refused part sends nothing.

**Mode transitions.** A request describes what the user wants to change, not every field the lamp needs.
The model selects the layout and available controls.  The runtime obtains the observations that layout needs,
resolves a complete target or refuses before writing, then checks the result against that target.
Writers encode the target.  Neither a mandatory field nor a suggested editor value implies a user preference.

Movie and Game share Video settings.  Switching source preserves applicable values; recalling a saved profile
applies its explicit choices.  A recognised non-video state can permit initial values on entry.
A missing or malformed reply is not evidence of that state.  Connection and refresh never initialise a mode.
Named scenes and music can use saved defaults; restoration is not a fresh request for today's default.

The device cache records the last deployment, not proof that its saved design is still running.
The coordinator ties confirmation to the current connection and appearance revision.  A new colour or
mode request, a conflicting report, reconnect or restart breaks that link.  Studio and the light use the
same check against the library version and content hash.  A numbered upload can show Custom, not a name.

Live confirmation belongs to the current command owner, not the saved library.  A matching preview can
show Custom without replacing the committed record.  The next preview clears the previous confirmation.

**Live preview.** Live requires power on.  Turning Live off stops preview writes without changing the draft or restoring the lamp.
Undo edits the draft only.  Save persists content; Apply changes the lamp.
A newer Apply or light command can take over (`superseded`).

## 5. Effect Studio

The coordinator translates Bluetooth failures into device errors.
Studio reports the outcome to the user. It does not handle Bluetooth exceptions or decide when to refresh the lamp.
An observed refusal, a missing required reply and a completed request without confirmation are distinct outcomes.
Failure to save an operation's result does not imply the light operation failed.

Studio owns only what HA cannot provide: canvas painting, effect authoring, requesting uploads and customising a built-in
mode's or scene's defaults. Everything else (power, colour, brightness, plain scene selection) goes through HA entities
and services. Studio has no device logic of its own: applying and refusing requests belong to the runtime,
which Studio calls as the light does, and `apply_custom_effect` reports `applied` only after activation (#684). Saved
data loads only at the current version of each HA `Store`, and the panel path (`ha-govee-led-ble/editor/<entry_id>`) stays
stable.

### 5.1 What Studio knows about a lamp

Studio reads and direct BLE operations honour the Home Assistant primary-light entity policy: `read` or `control`
permission grants Studio viewing, and `control` grants that light's physical operations. Shared library, default and
configuration changes are administrator-only.

Studio knows features, never models. The SKU reaches the panel only as a label. The panel has one screen per feature,
and no panel table, file, editor or test names a model. A model has no Studio file: on disk it is `__init__.py`, the
`.ksy`, an optional `scenes.json` and its matchers.

**Per device, not per model.** The integration describes each light from its resolved model (`coordinator.resolved`),
so a feature an identity lacks is never offered. There is no catalogue of every model: the panel asks for the
configured lamp only, and Studio holds no second list of what a model can do.

**One owner for each fact.** The model's mapping says what the lamp can do: scenes, music modes and settings, video
settings, segment count, light sources and zones, Kelvin range, and which effect kinds it uploads with their routes.
Shared Python in `models/` says how to author for each kind a route declares: the standard paint styles, palette style
table and colour limits, and layer fields by name. They attach to the route automatically, and a model overrides single
fields where the reference differs. A model repeats nothing shared. There are no starter drafts: Studio offers what the
reference offers that lamp, nothing invented.

**Effect operations are separate facts per device.** Playing a built-in scene, editing a palette scene, uploading a
painted effect, a single or multi DIY, an authored layered effect, and a model's own effect bodies are each a separate
fact on the mapping, each varied by rules, each with its own upload route and start code where it has one. A model can
play scenes and music with no DIY, or take single but not multi DIY (H6022). Where an upload lands (a
temporary start code or a number from a range, which the integration derives and never asks for) is a lamp fact on its route; a mode
reply that names a start code does not prove what content is there.

`Model.effects` maps each uploaded effect kind the lamp takes (painted, palette, combined palette, layered) to its
`EffectRoute`: the upload format (`Transfer.BYTE_INDEX` or `Transfer.EARLY`), the selector that starts
it (`Start.DIY` or `Start.SCENE`), and its start code or slot range. Rules vary the map like any setting. The frame
guard lets an upload travel only in a transfer one of the model's routes declares; A3 also carries scenes and music
bodies on every lamp. A route needing another framing is added with the first model that needs it, never ahead of it.

**The device lists its Studio items.** The `device` command sends the resolved `catalogue` and `effect_categories`.
The panel offers Video, Scenes, Effects, Canvas, Multi-Layered, Reactive and Advanced only where available.
Segment RGB control gives Canvas (`static_rgb`), which sets static colours. A painted upload route gives Paint
under Effects; it is not Canvas. The matrix editor also uses the label Canvas for simultaneous layers,
but both its Canvas and Animation modes compile `drawing` uploads, not segment writes.

The shared editors use the supplied limits, defaults and choices, including the segment count for Canvas and the
brightness zones for Video. A new editor or control is shared and added with the first model that needs it.
Multi-part authoring is [not built](known-problems.md#unbuilt-features-and-known-defects).

**Scenes and defaults.** A lamp's scenes are its own catalogue's, the raw `scenes.json`, loaded once and lazily off
the event loop, never per device. Music, video and scene defaults come from `scenes.json`, `Model.music` and
`Model.video`. Names from other catalogues are a [compatibility concern](compatibility.md).

**The integration validates; the panel asks.** A draft is checked by the `validate` command with content, the same
compile that runs on apply, and the panel shows the reasons it returns. The panel uses the description's ranges only
to set up its controls.

**Content kinds are named for their shape:** `painted`, `palette`, `layered`, `static_rgb`, `native_diy`, `music`,
`video`, `scene_palette` and so on, and no stored content names a model. Saved items under the old model-named kinds
need [upgrade handling](compatibility.md).

**Checked by the generic model test:** every authoring spec a model's routes produce uses a shared shape and
parameters the compiler accepts.

## 6. Polling and other decisions

- **Polling:** Release is the default and Hold is available on every model.
  Release connects and reads identity, state and settings every 30 s, then frees the connection.
  Hold keeps the connection open. By default it reads power every 2 s (`Pacing.hold_poll`), brightness and mode every
  15 s (`state_poll`), and segment pages every 60 s (`segment_poll`). The regular power read keeps the link active:
  the H617A ended it 10.0 s after our last frame in 12 of 12 samples ("remote user terminated").
  The reference's recurring read is power only; the extra reads let HA follow changes made with a wired remote.
  HA applies unsolicited power and brightness reports at once and rereads state and settings after an outside power
  change. A connected lamp is polled even when it stops advertising. Otherwise HA must see it on a connectable scanner.
  State reads, on a new link or an open one in either mode, yield to queued requests between
  exchanges, including before a read retry, so a command waits for at most the reply in progress.  Identity reads
  never yield.  Reads cut short on a new link resume behind
  the queued requests, unless the link has closed; those on an open link stay due for the next poll.  An in-flight
  GATT write is not interrupted, and command confirmation still requires its own evidence.
- **Availability:** setup needs a successful check.  After it, a check that cannot reach the lamp or gets no
  usable reply is skipped and the entities keep their last state; only an identity conflict still fails it.
  Availability then follows Bluetooth: a lamp HA can see stays available, and a command that cannot reach it
  reports its own error.  This differs from the reference's "disconnected" label on purpose, because HA sends no
  commands to an unavailable entity.
- **Model inference from title and advertised-model auto-switch** are kept, isolated in the config-entry setup path.
- **Home Assistant norms for BLE lights** ([Bluetooth](https://contributors.home-assistant.io/core/integrations/bluetooth/), [adapters](https://www.home-assistant.io/connectivity/bluetooth/), [ESPHome proxy](https://esphome.io/components/bluetooth_proxy/)): list `bluetooth_adapters` as a dependency; never start our own scanner; look the
  device up with `async_ble_device_from_address(..., connectable=True)`; do not reuse a `BleakClient` between
  connections; connect through `bleak-retry-connector` with a timeout of at least 10 s. A held connection keeps a
  proxy slot (local adapters hold about 5 to 7, an ESPHome proxy defaults to 3), so releasing a link quickly is the
  slot-friendly default. Polling uses a timer because a held link cannot rely on advertisements to trigger reads.
