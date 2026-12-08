# Architecture

Paths below are relative to `custom_components/ha_govee_led_ble/` unless they start with `tests/`, `frontend/`, `scripts/` or `tools/`.

## 1. Principles

1. HA does everything it can: Bluetooth stack and proxies, entities, state, restore, readiness, polling, Kelvin maths,
   versioned storage. We use its patterns rather than working around them, and never build our own version of
   something HA has. We only teach HA how to talk to Govee devices.
2. Kaitai is the protocol source of truth: one schema per SKU, built from shared blocks with neutral names.
3. A model is data only. Its `Model` declaration grants capabilities; importing a block grants nothing.
4. Common code owns all behaviour. Model-specific code is not written in shared source, in a model folder or in tests.
5. State is optimistic but marked unconfirmed until the evidence the mapping declares for that capability confirms it
   (§4). Nothing is ever confirmed by a timer. Pacing the hardware needs (`Pacing` on the model) is a protocol fact.
6. One word per idea, as §3.1 defines them. Retired words (revision, partition, variant as an identity, pact, goods
   type, profile, grammar, and modern/legacy/pending as identity names) do not come back in code, tests, docs or agent
   instructions. "Legacy" still means old user data we migrate or clean up.
7. Files sit where the layers in §2 say, named for what they hold; a model's folder and files are named for its model.
8. Tests are as concise as the code and test the core components at their boundaries (the fake lamp, HA services):
   not each model separately, not private internals, and never a patch over a fix that belongs elsewhere. A round of
   review and fixes tightens the code: it states its line changes and aims for no net growth in code or tests.
9. Agent instructions and skills are short, accurate and current. Stale guidance is a bug.
10. Release is the default connection mode; hold is an option on every model.
11. Compatibility with earlier releases is kept as far as is practical, never at the cost of these principles.
    [Migration](../migration.md) holds what helps users move over.

## 2. Layers

Imports only point downward; `tests/test_layers.py` checks that integration subpackages import only the layers below them.

| Layer | Package | Owns | Must not know |
|---|---|---|---|
| HA | integration root (`light.py`, `config_flow.py`, `__init__.py`, …) and `studio/` | Entities, services, config flow, diagnostics; Studio sessions, storage, WebSocket, panel and editor contracts | Bytes, SKUs |
| Effects | `effects/` | Effect model, compiled to Runtime intents; reads catalogues from Models | HA, connection |
| Runtime | `runtime/` | Connection, identity, device state, command execution, status decoding | HA entity classes, SKU literals (it receives a resolved model object) |
| Models | `models/<sku>/` + `models/` vocabulary | Per-SKU schema, supported protocol IDs, rules, mapping, scene and Studio catalogues (a model may name another model's folder for its scenes) | Runtime state |
| Protocol | `protocol/`: `blocks/` (shared Kaitai), `writers/`, `generated/` (build output), framing, advertisements | Bytes on the wire | Everything above |

HA requires platform modules at the integration root, so the HA layer stays there rather than in a sub-package.

**Where a shared change lives:**

- **Wire layouts, writers and scales:** `protocol/blocks/*.ksy`, `protocol/writers/`, `protocol/converters.py`; one frame's header, checksum and schema guard in `protocol/frame.py`; multi-frame uploads in `protocol/transport.py`.
- **Capabilities, rule inputs, reads, registers and parts:** `models/vocab.py`; catalogue loading in `models/catalogue.py`; the checks every model must pass in `tests/models/check.py`.
- **Connection, identity, state and command execution:** `runtime/link.py`, `identity.py`, `state.py`, `device.py`, `commands.py`, `intents.py`, `status.py`.
- **Effect compilation:** `effects/`.
- **Entities, services and translations:** the platform modules and `services.py` at the integration root, plus `strings.json` and `translations/en.json` for each new `Part`, register entity, service or error key.

## 3. A model on disk

```
protocol/blocks/               # shared Kaitai, neutral names (never a SKU name); writers in protocol/writers/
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
  `tests/models/check.py` validates every model (Kaitai paths exist, params allowed per axis). Axis parameters are typed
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
| Device | One user's light in Home Assistant: one config entry, one HA device. Users think only in models ("my H617A"); anything about one device is shown on that device, never as a separate edition of the model. |
| Product type | The vendor's catalogue number for a product (H617A 73, H618A 74, H6199 24). Several SKUs can share one. Docs only: nothing reads it from the lamp. |
| Protocol ID | Two numbers the lamp reports, written `10/1`: the **protocol type** and the **protocol code**. Their separate meanings are not established, so a list of supported IDs is matched whole; a rule may still test the type or code as a range where the reference does. |
| Supported protocol IDs | The exact list a model accepts. Older lamps, which broadcast no protocol ID, are always supported (decided 2026-12-04). The reference keys its lists by product type and sometimes accepts ranges; an exact per-model list is a deliberate choice. A model may list **none** explicitly, for lamps that never report one (see sources below); the checker and the unlisted case learn this with the first model that needs it. |
| Hardware version | The controller's chip and board, fixed at the factory. First number: chip family. Second: chip model. The third number's meaning is unproven. |
| Firmware version | The software on that chip. Numbering is per chip, so a new chip can start again at `1.00.xx` (H618A on chip `3.08`). |
| Wi-Fi hardware / firmware version | The Wi-Fi chip's own versions, reported by models with one (H6199, queries `0x20` and `0x21`). Part of identity where a model reads them: the H6199's video settings depend on them, as in the reference. |
| Identity | Everything known about the lamp: protocol ID, firmware, hardware, any extra versions, and where the model needs them the Bluetooth name, the advertisement's encryption flag, the encryption handshake result and values the user configured. |
| Identity source | Where a model gets each identity value: advertisement, query, handshake, marker reply, Bluetooth name or configuration. Declared per model, never assumed. |
| Rule | A model setting that depends on identity, written as data. |

Retired: **revision**, **partition**, **variant**, **pact**, **goods type**, and the group names `modern`, `hw102`,
`legacy` and `pending`.

**Cover a model completely (maintainer, 2026-12-04).** Supporting a model means supporting every protocol ID the
reference lists for it and every feature its lamps have. A feature is on for all of the model's lamps unless a rule
backed by evidence says otherwise, and a rule limits only on factors that actually matter: if firmware does not
matter, nothing waits or blocks on firmware. A protocol ID we
do not list is a miss on our side, not an expected case. If one appears anyway, the device is treated like the
model's newest listed protocol ID (highest protocol type, then code), keeps working, and is marked experimental
(decided 2026-12-04). This is a deliberate deviation: the reference hides the controls and asks the user to update,
quoting the model, product type and protocol ID. Instead, an HA repair asks the user to report it, with a new issue
pre-filled with the model, protocol ID, firmware and hardware (no YAML override).

**One path for every model:**

1. Learn the identity from the sources the model declares. The protocol ID normally comes from advertisements, because
   HA always listens. Every lamp is registered with HA for active scanning, so scanners that can ask for the scan
   response do; how a user's proxy scans is left to HA and the user (decided 2026-12-04, nothing more advanced for
   now); a model whose lamp also answers a protocol ID query declares it, and only then is the query a
   fallback. Firmware, hardware and extra versions are queried on connection, after any encryption handshake.
2. Check it. Two different protocol IDs at once, or a query that disagrees with the advertisement, is a conflict:
   refuse and log it. A protocol ID the model does not list is not refused: it is handled as above, and a lamp that
   advertises none gets each rule's "otherwise".
3. Only then is the device ready. Readiness uses HA's own mechanism: setup's first refresh makes the model's
   connect reads, and if a required one goes unanswered it raises "not ready", so HA retries setup and shows why.
   As in the reference, an unanswered required query is sent again until it is answered; more than ten unanswered
   in a row end the link (decided 2026-12-06), so setup is retried, or the next poll reconnects. An optional read
   (the Wi-Fi versions) is asked once per connection and never holds setup. A write whose confirmation reads end
   the link stays requested until a new connection reads it. Identity traffic itself (handshake and identity
   queries) is always allowed. Identity is not stored across restarts (decided 2026-12-04: wait for HA readiness,
   never jump the gun).
4. Identity belongs to the lamp, not the connection (decided 2026-12-04, after hardware showed the cost). A
   disconnect never clears it and commands never wait for it again. Every new connection reads it: a firmware update
   reboots the lamp, which ends the link. If the new identity changes what the rules give, or the lamp reports a
   different protocol ID from the one first seen, the entry reloads, as HA does when a device's capabilities change.

**Identity is complete before any action (decided 2026-12-07, a deliberate return to the reference).** The
reference reads in two places. Adding a lamp reads its versions only (firmware, hardware, then a model's extras such
as the H6199's Wi-Fi versions) and keeps them with the account. Opening its control page sets the lamp's clock, then
reads the state in that device's own order (an H6199 reads brightness and gradual before power), using the stored
versions until the lamp reports them again; the page is ready after the mode reply. At add time a missing firmware or hardware reply
fails the connection; only the Wi-Fi versions (and the Wi-Fi MAC) may go unanswered. We do the same: firmware and
hardware, and the protocol ID where a rule names it, are required; HA's "not ready" retry covers a missing reply. The
earlier decision that identity unlocks each action on its own (2026-12-06) is narrowed to this: rules still choose
each setting from the identity, but the identity is complete before any action, so no action is ever built while a
required value is unknown. A version the lamp has not reported (only an optional one can be missing by then) holds
no condition, so its feature is not offered until the lamp reports it, and its arrival reloads the entry like any
identity change. Rules may vary status reads; identity reads and the retained palette stay fixed, since they are used
before any rule applies.

**A model's reads (decided 2026-12-07).** `StandardStatus` keeps two declarations apart, named for what they are; a
value may be in one, the other or both:

- `connect`: what a new connection reads once, each read required or optional. Which reads, and which are required,
  come from the reference; the order is ours (decided 2026-12-07, a deliberate deviation): firmware, hardware and a
  model's version extras first, because we keep no stored copy and the versions decide how replies are read; then
  power, brightness, mode and the segment pages, the same for every model, with a model's other extras after them.
  We do not set the clock: we offer no timers, so connecting changes nothing on the lamp. A model on the standard
  sequence names nothing.
- `polled`: what a held connection keeps up to date by asking again, each read on a clock from the model's pacing
  (power every poll; brightness and mode, and the segment pages, on their own clocks). The lamp's own reports and the
  reads after a write (`Model.confirm`) keep values current too. `reread_on` names the events after which the
  connect reads (identity aside) and the settings are made again: today, power changing outside the integration.

Our poll, not the reference's heartbeat (decided 2026-12-07, a deliberate improvement). While connected, the
reference's only recurring read is a heartbeat: a power read every 2 s by default, skipped while a transfer is busy,
and ignored until the connect reads have finished. It makes the connect reads again when the heartbeat shows off to
on and after a power-on write is acknowledged; versions are never read again within a connection; brightness and mode
writes trust their acknowledgement. Because the heartbeat carries only power, the reference misses a change made with
the lamp's wired remote (mode, colour, brightness) until the lamp is switched off and on or reconnects. Our poll reads
state on its clocks, so Home Assistant follows the remote. `polled` describes that poll; there is no heartbeat support.

**Worked out from the identity as it is now (decided 2026-12-07).** Anything that depends on a lamp's identity (its
Studio categories, the features and effects it offers, the route an effect starts by and what Studio then expects to
see) is worked out from that lamp's resolved identity, never from the model as declared and never kept from before
setup read it. The resolved identity is fixed while the entry is loaded because any change to it reloads the entry.
Choices made before any lamp is known (setup and option forms, entry migration, whether Studio is registered, which
entities exist) offer what some identity of the model takes, and the lamp's identity then narrows them.

Diagnostics and the setup retry message name the missing value and its source. The protocol
ID is checked again on every connection. An advertisement without a protocol ID (no manufacturer data, broadcast
version 0, or no magic) never replaces one already seen; a lamp that has never advertised one gets each rule's
"otherwise" for it, and a protocol ID that arrives later reloads the entry like any identity change. Only `x.yy.zz` versions parse; anything else leaves that value unknown.

**Rules are data, not code.** Any model setting may vary with identity: how the lamp speaks (a status layout, a write
format) as well as which features it has. A rule is an ordered list of cases, each a condition and an outcome, ending
in a written "otherwise". For example, H618A segment read-back: protocol 3/1 on hardware 3.00.00 or later gets
four per page (a labelled deviation); otherwise three per page.

**One rule per reference check (decided 2026-12-07).** A rule mirrors exactly one check and names it, because the
reference sometimes has several different checks for one feature. It gives only the facets that check decides: a whole
setting, one field of it (`scenes.scene_formats`) or one member of a set (`caps.segment_brightness`). One check may
decide several facets (the H6199's command language decides its writers, music and status). No two rules give the
same facet, so rules never conflict and their order does not matter. A value that follows from another is worked out,
never stated: where an identity does not read its section pages, its section writes are confirmed by acknowledgement.
Whatever must cover every identity (entities, effect names, the checker) resolves the model for sample identities
(each version a rule names, the one just above an exact one, the lowest, an optional version unreported, every
listed protocol ID and none), never for combinations no lamp can have. The checker flags a rule whose facets change
independently across its cases: that is two checks welded into one.

The conditions a rule may use are:

- protocol ID is one of a list;
- firmware or hardware is at least a value;
- hardware is below a value: with "at least", one hardware range. Chip families and chip models are hardware ranges
  (the H6199's chip family 3 except chip model 4 is two ranges), so no rule needs them as separate values;
- a version is exactly one of a list;
- the Bluetooth name, the encryption flag or handshake result, or a configured value;
- protocol type or code in a range (protocol type 10 or later);
- firmware and hardware in the same family (the first part equal), where the reference compares them that way;
- a value is known, or unknown.

Conditions inside one alternative must all hold. A rule may list alternatives, and any one passing is enough.
Versions compare part by part as numbers, the way the reference behaviour compares them, including across chip
families. One shared helper (`models/versions.py`) parses versions; no model does its own number handling.

This replaces master's 31 revision-policy modules, the `-legacy`/`-pact3` grammar suffixes,
`PACT_WIRE_ROUTE_MODELS` and most of `protocol_transforms.py`. Pacing is the one setting no rule varies: identity
is read with it, before any rule can apply.

**No catch-alls.** A rule's "otherwise" is a written outcome for one setting, never a fallback for unknown lamps:
a lamp with an unlisted protocol ID is resolved as the model's newest listed one, never through an "otherwise".

**Deliberate deviations are labelled.** Where a real lamp contradicts the reference behaviour, the rule says so and
points to the evidence. Example: an H618A on protocol 3/1 with hardware 3.08.01 and firmware 1.00.11 gives complete
read-back although its firmware number is below the threshold (kept as master had it: hardware 3.00.00 or later). Copying a reference quirk is also a recorded decision,
not an accident.

**Names say what a thing is**: "scene format 1", "segment read-back", never "modern" or "legacy".

**Kaitai.** Where layouts differ, the model's `.ksy` describes each one, and a rule chooses which applies, passed in
as a parameter where a block takes one. Conversions Kaitai cannot describe, such as fitting an authored effect to the
installed light count, are named after what they do and driven by the model's data, never by a firmware number in
shared code.

**Examples.**

| Model | Supported protocol IDs | Rules |
|---|---|---|
| H617A | 10/1 | Scene format 1: firmware ≥ 1.06.00 and hardware ≥ 1.00.03. |
| H618A | 2/1, 3/1 (spoken the same way) | Segment read-back: the two cases above. Scene format 1: firmware ≥ 1.06.00 and hardware ≥ 1.00.02. |
| H6199 | 1/1, 2/1, 3/1, 4/1 | Writers: 1/1 uses its own brightness, colour, music and DIY upload writers. Several features each mirror their own reference check (uploaded scenes, sound effects, AI effects), using protocol ID, hardware ranges and firmware. |
| Original controllers (H6138, H6139, H6159, H6181, H6182) | none, beside their listed IDs | Bluetooth name prefix, exact firmware and hardware, sometimes the handshake's plaintext marker. |

**Product type** stays a documentation hint about which SKUs may behave alike. It is never a rule input.

**Still to apply.**

| Where | Becomes |
|---|---|
| `runtime/identity.py`, `coordinator.py` | A protocol ID query, refused when it disagrees with the advertisement: with the first model that declares one |
| `protocol/blocks/advertisement.ksy` | The encryption flag (bit 6 of the first byte): with the first model whose rules use it |

## 4. Runtime: what replaces the coordinator

Small components, each owning one thing, behind one thin `DataUpdateCoordinator` that HA entities subscribe to.

| Component | Owns | Replaces |
|---|---|---|
| `Link` | HA Bluetooth device lookup, `bleak-retry-connector`, hold/release, encryption session, notify subscription | connection code in `coordinator*.py`, client hygiene (#549, #765) |
| `Identity` | Gathering the lamp's identity (§3.1) from advertisements and replies; whether the values setup needs are in, and which values each action's rules still wait for | `PactIdentityState`, revision policies, identity timing (#418, #569, #634) |
| `DeviceState` | Per-field `observed` and `requested` values with confirmation status; last observed static baseline | expectations, verification, "recovery" machinery |
| `Commands` | intent → mapping → Kaitai writer → frames → send → await declared evidence. The first request goes out at once; later ones coalesce latest-wins per control (CONTRIBUTING:113). The last state-changing request's owner lets Live/foreground supersede (#812, #708, #740); what a write may also change (a left effect, power, DreamView members) is read back after it; a request answers whether the lamp confirmed every value it asked for, which Studio's Apply, Live and Cancel report | builders, transforms, guarded sends |
| `Status` | Decodes notifications/replies with the status layout the model's rules choose into `status_core` fields → `DeviceState` | 41 status decoders, status code in `coordinator_status.py` |
| `Effects` (runtime side) | Uploads run through `Commands` as intents that `effects/` compiles; effect readback where the device supports it | upload paths in the coordinator |
| `Recovery` (inside `Commands`) | Only what HA does not already do: re-subscribe after reconnect, read identity before the waiting command is built and state after it is sent. It never infers state. A disconnect ends only the waits for replies; identity and state belong to the lamp. A held link the lamp ends is reconnected through the routine refresh | reconnect/rebaseline chains |

Confirmation rule: the mapping declares, per capability, what confirms it: an ACK, a field reply or segment pages.
A mismatch is never accepted: the evidence is read again at once. An ACK or `aa 05` echo does not
confirm segment Kelvin (#429, #476, #548). Write-only capabilities are confirmed by a delivered, acknowledged write.
Until confirmation, the value stays requested and `assumed_state` is shown. Nothing is confirmed after N seconds. If
the next routine read still contradicts the request, the lamp's value wins and the request is dropped, never marked
confirmed: something else changed the lamp, or it refused.
Fields the device cannot report show `unknown`.

Settings (decided 2026-12-05, mirroring the reference; H6199 video settings first). A setting is a lamp value
that changes only by command, such as white balance, blank screen or a camera register. Each is one building block:
a shared Kaitai query, reply and write, a `Read` named after the reply field, and an intent. The rules say which
settings an identity has (`Model.setting_reads`).

A one-value setting is a `Register` (gradual, strip direction, camera position), written with `SetRegister` and
read back by its own query. A register is independent of how it is shown: H6199's camera gradient select and a
strip's gradual switch (`Model.switches`) both write the gradual register, and neither brings the other. A
register's entity exists while any identity of the model shows it, and is unavailable on one that does not.

- **When to read:** when a link opens, and after the routine poll sees power change outside the integration (a
  remote, the lamp's button, a schedule). The routine poll never reads settings.
- **How to write:** fill everything the intent leaves open from the last reported value (`intents.complete`), so a
  write changes only what it names. The model's default applies only to a value never reported.
- **What confirms a write:** the lamp accepting it, as the reference takes it. A mode that carries settings is
  confirmed by its mode reply, which also reports those settings.
- **Several settings at once:** an intent splits into steps (`intents.steps`), each sent with its own evidence.
  Every step is built before anything is sent, so a refusal sends nothing.

Parts (decided 2026-12-06, as the reference shows a lamp built from separate lights: one device, a control block per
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

Static baseline (issues rank 1: #745, #451/#715/#716, #776, #806) is owned by `DeviceState` with three sources: an
observed reply, a delivered-and-acknowledged write, or a declared cold read of the retained palette while an effect
runs (`retained_palette_readback` capability). A disconnect keeps it: the reads after a new connection correct it,
and a release we chose is no different from one the lamp chose. One code path, not spread across admission, attach
and reload. It holds only what this identity can be told (decided 2026-12-07): section colours where it takes them,
else its one colour; section levels only where it takes section brightness; part flags only once the lamp has
reported them.

**Putting a lamp back (decided 2026-12-07).** One runtime request (`PutBack`) puts a lamp back as a snapshot found
it, the same for the light's effect off and Studio's Cancel, and never touches power. A snapshot (`Device.snapshot`)
holds what the lamp reports and a request can write again: the scene, music or video it ran, where one request starts
it again exactly (a scene sharing its selector is the one last asked for), else its static appearance; and its
brightness, registers, display settings and video mode settings, each written back only where it changed. The light's
effect off puts back the static appearance alone. Leaving an effect for the static appearance is refused before
anything is sent where the identity has no static colour write, and is confirmed by the mode read reporting static.
Effect off with a colour sends only the colour, which leaves the effect itself. Every request a call makes is checked
before any is sent, so a refused part sends nothing.

**What a named effect means on a lamp (proposed 2026-12-07).** A scene, music mode or video mode is run by name from
the light, an automation, Studio's Apply or Live, and Cancel resuming it. One runtime answer settles its settings, in
this order, the first that has a value winning per setting:

1. What the request itself sets: a saved item's speed, Live's content, a service call's fields.
2. What the lamp last reported for that effect: today a video mode's own settings, reported while it runs and kept
   across restarts. A setting the lamp does not report (a scene's body or speed, music sensitivity) has no value here.
3. The lamp's saved default for that effect: the user's own version of a scene (its body and speed) or of a music or
   video mode, saved from Studio or from Live. It is the integration's data per lamp, kept in the existing storage
   format, and applies whether or not Studio is on; Studio only edits it. Saving one equal to the catalogue's removes
   it; resetting removes it, and the next request falls back to the catalogue.
4. The catalogue's or the reference's own default.

Every entry point goes through that answer, so the light, Live and Cancel cannot disagree. A snapshot records the
effect a lamp ran and whether it ran by name or with settings of its own; Cancel starts it again through the same
answer, and sets what the lamp last reported back to the snapshot's values where a preview changed them without the
lamp showing it (a video mode's settings while another effect now runs). Saved items whose content is an edited scene
or music mode compile to the same requests a saved default makes, so both run through one path.

**Live preview is one mechanism for every model (decided 2026-12-07).** It is never worked out per lamp: a model is
Studio-compatible by describing itself. Live runs only while the lamp is on; the reference never sends an effect to a
lamp that is off, and has no preview restore of its own. The first Live write takes a snapshot, and Cancel puts it
back (outcome `restored`). Where the lamp ran an effect no request starts again, Cancel puts back its static
appearance instead (outcome `restored_static`). An identity that runs no such effect and cannot be put back
(`Model.restorable`: no static colour write, or no section pages to read the colours it would write back) runs Live
as live only, says so on the Live control, and turning it off leaves the effect (outcome `live_only`). A put back the lamp does not confirm is a failed Cancel (`device_state_unconfirmed`).

## 5. Spikes before lock-in (cast the net)

Each spike is small and thrown away afterwards; only the decision is kept.

1. **Mapping format:** YAML with a JSON schema vs typed Python declarations, both written for H617A and H618A.
   Judge on Haiku-writability, validation errors, loader code needed and readability for a reviewer.
   *Lean: typed Python, because it needs no loader and gets type checking for free. Data-only, no logic.*
2. **Rules** (§3.1) for H618A (read-back layout by version, plus the protocol 3/1 deviation) and H6199 (protocol 1/1
   wire route, chip-family firmware minimums) expressed in the chosen format.
3. **One dialect block:** `wire_dreamcolor` for H6125 generated from Kaitai, compared byte for byte against the baseline.

## 6. Effect Studio

Studio is retained, but reworked after the backend. During the backend rebuild, the Studio WebSocket API, the stores,
`apply_custom_effect` and its deployment phases (`applied` only after activation, #684), preview restore and the panel
path stay as the contract specifies. They are backend contracts checked from gate 2. Only the frontend UI may break on
the `rebuild` branch until the rework phase, apart from eight commands that answer "unavailable" until then
(known-problems). In the
rework, Studio owns only what HA cannot provide: canvas painting, effect authoring and uploads. Everything else (power,
colour, brightness, scene selection) goes through HA entities and services. Studio has no device logic of its own:
applying, refusing and putting a lamp back are the runtime's, which Studio calls as the light does (maintainer,
2026-12-07). Saved data loads as-is; any format change
uses HA's versioned `Store` migration.

### 6.1 What Studio knows about a lamp (proposed 2026-12-06, final at lock-in)

Studio knows features, never models (maintainer, 2026-12-06). The SKU reaches the panel only as a label. The panel
has one screen per feature and one editor driven by the description; no panel table, file, editor or test names a
model.

**Per device, not per model.** The integration describes each light from its model after the rules
(`coordinator.resolved`), so a feature an identity lacks is never offered. Studio holds no second list of what a model
can do: today an H6199 is offered advanced effects even where its rules remove layered uploads.

**Two kinds of fact, one owner each.**

| Fact | Owner | Examples |
|---|---|---|
| What the lamp can do | The model's mapping (`models/<sku>/__init__.py`), varied by rules | Scenes, music modes and settings, video settings, segment count, light sources and zones, Kelvin range, which custom effect categories it uploads |
| How to author for it | The model's `studio.json`, in shared vocabulary, varied by the same rules where needed | Effects and their parameters, templates, palette limits, layer fields by name, zone geometry |

`studio.json` repeats nothing the mapping says; today its `profiles`, `custom_effects` and music and video limits do.

**Effect permissions are separate facts per device (decided 2026-12-06).** Playing a built-in scene, editing a palette
scene, uploading a painted effect, a single or multi DIY, an authored layered effect, and a model's own effect bodies
are each a separate fact on the mapping, each varied by rules, each with its own upload route and start code where it has one (a built-in scene may start by its code alone). A model
can play scenes and music with no DIY (H1A43), or take single but not multi DIY (H6022). Studio's categories are
worked out from these facts, never declared beside them. Where an upload lands (a temporary start code or a slot the
user consents to overwrite, and the slot range) is a lamp fact too; a mode reply that names a start code does not
prove what content is there.

How it is built (2026-12-06): `Model.effects` maps each uploaded effect kind the lamp takes (painted, palette,
combined palette, layered) to its `EffectRoute`: the transfer its body travels in (`Transfer.A3`, or `A1` on the
early language) and the selector that starts it (`Start.DIY` or `Start.SCENE`), with a fixed start code where the lamp
has one. Rules vary the map like any setting. Studio's categories come from it (`STUDIO_CATEGORIES`). The frame guard
lets an upload travel only in a transfer one of the model's routes declares; A3 also carries scenes and music bodies
on every lamp. A route needing another framing (a frame that is not 20 bytes) is added with the first model that
needs it, never ahead of it.

**A lamp's scenes are its own catalogue's (decided 2026-12-06).** Names from other catalogues are migration, deferred
(known problems).

**Effects describe their own parameters.** Each effect declares its parameters as data: name, control (slider, choice,
palette, colour, toggle, segments), range or choices, default, and which layers or zones it applies to. One editor
renders any effect from that. This replaces the per-model editors and the panel's per-model policy table: a quantity
choice, a palette minimum per preset, a zone's segment count and template ID prefixes all become parameter facts.

**Layouts are shared shapes:** painted segments, palette DIY, layered (named layer fields, not bit masks), zones (named
zones, each with its own segments and effects) and light sources (independent sources with their own effects, such as
a projector's optics). A model picks shapes. A new shape is a shared addition, never a model's.

**The integration validates; the panel asks.** A draft is checked by the `device` command with content, the same
compile that runs on apply, and the panel shows the reasons it returns. The panel uses the description's ranges only
to set up its controls.

**Content kinds are named for their shape** (maintainer, 2026-12-06). Stored kinds named after a model
(`h617a_painted`, `h6179_single_diy`, …) are renamed through a versioned `Store` migration in the Studio rework,
accepting that an older release can no longer read the saved effects (contract §4).

**Checked by the generic model test:** every effect in a model's Studio data uses a shared shape and parameters the
compiler accepts, and every template compiles for every identity that offers it.

## 7. Tests

| Test | What | Where |
|---|---|---|
| Common code | Runtime components with a fake `Link` at the BLE boundary (pytest-homeassistant `MockBleakClient`, `inject_bluetooth_service_info`) | `tests/runtime/` |
| Model consistency | One generic test over every `models/<sku>/`: the schema compiles, every capability maps to a writer/field, converters exist, catalogue codes are valid, Kelvin range declared | `tests/models/test_models.py` |
| End to end | A fake device driven through HA services → frames out → replies in → entity state | `tests/e2e/`, a handful |
| Unique behaviour | Only for `quirks.py` code | beside the quirk |
| Contract | Golden config entries, registry rows, storage files, restore-state from master load unchanged; per-SKU unique_id snapshots (incl. switch-suffix swap, translation-key number ids) | `tests/contract/` |
| Issue replays | Captured evidence frames for hardware we don't own (57 cases) replayed through `tests/e2e` | `tests/e2e/replays/` |
| Byte baseline | Temporary: per-identity × intent bytes vs `tools/rebuild_baseline/baseline.json`. Fate at the audit gate: §9 | `tools/rebuild_baseline/` |

Not tested: Kaitai output itself, HA internals, one test per device, one test per bug report.
`capture.py` imports master code, so it runs from the reference worktree, not from `rebuild`.

## 8. Gates

1. **Framework:** layers, blocks, runtime components, H617A model only. Unit tests green.
2. **H617A checkpoint (formal):** mounted on HA dev and fully working on hardware, including `apply_custom_effect` and
   Live apply/cancel through the existing WebSocket API. Contract tests pass. Needs a book-of-work approval.
3. **H618A and H6199** on hardware. Revisit every provisional decision here.
4. **Proving set** (maintainer, 2026-12-06): first capture full per-identity baseline bytes for every model (the
   baseline held them for 3 of 48, hashes only for the rest). Then migrate one model per gap the first three left,
   each matched byte for byte: another write dialect (H6125), independent light sources (H60A6), configured strings
   and installed IC count (H705A), RGB without Kelvin (H70C2) and identity from the Bluetooth name, under which
   the reference reads the protocol ID or not (H6181). Each action names its writer in the model (`Writers`); the
   runtime has no branch on a command language.
5. **Lock-in:** the decisions in §3–§6 become final; then skills and CONTRIBUTING are updated.
6. **Bulk migration:** all remaining models in one pass, checked against the byte baseline and the generic consistency test.
7. **Studio rework.**
8. **Audits:** per-model comparison with master, issue acceptance cases, delete the baseline tool.

## 9. Open questions and known tensions

- **Decided: unowned models (maintainer, 2026-12-03).** During migration, every model must match the byte baseline. Each
  mismatch is traced through old and new code and resolved as either a new-code mistake or a deliberate fix of an
  old bug. At the audit gate, `govee-model affirm` checks each model against the evidence. After that, the baseline is deleted
  and the owner evidence replays (§7) stay as the permanent guard.
- **Proxy slots under hold:** dropped (maintainer, 2026-12-06). HA's Bluetooth integration already reports each adapter's and proxy's connection slots.
- **Polling (decided 2026-12-05, after the reference):** one mechanism, HA's coordinator poll. A held link is polled
  every `Pacing.hold_poll` seconds (2) for power alone, as the reference does; that keeps it busy, and the H617A ends
  a link 10.0 s after our last frame ("remote user terminated", 12 of 12 samples). When power changed outside HA,
  everything is read, settings included. Unlike the reference, which watches a lamp only while its page is open and
  reads again when it reopens, HA also reads brightness and mode every `state_poll` (15 s) and the segment pages
  every `segment_poll` (60 s), so a remote's colour or scene change is seen. A brightness or power the lamp reports
  unasked is applied at once, and a reported power change also has the next poll read everything. Release mode polls every 30 s, connecting and reading everything each time. A lamp HA cannot see
  advertising is not polled at all.
- **Evidence marker:** done. `speculative/` stopped meaning anything (196 of 221 schemas, mostly Supported); the
  directory is gone from the rebuild and evidence is per model (`experimental`, `confirmation_issue`).
- **Model inference from title and advertised-model auto-switch** (contract §1.5) are kept for compatibility, but
  isolated in the config-entry setup path.
- **DreamView:** member handover is dropped (contract §5), so nothing writes into other config entries or HA's
  private store. Only the lamp that holds a group is controlled.
- **`async_entity_id_changed`** opt-in required by HA 2026.11 for `light.py`: do it in the rebuild.
