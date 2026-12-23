# Model evidence

This guide is generic: what to consider and how to navigate.  Record one model's findings in its rules,
tests or [known problems](known-problems.md), never here.

Work in this order: identity, active page, capabilities, behaviour.  Each step decides what the next may compare;
bytes compared on a page the lamp never opens prove nothing.

## Start here

Begin with the failing user action, the exact identity and the observed outcome.  Identity means the SKU, the
advertised name, protocol ID, firmware and hardware.  Keep what the lamp did separate from the reporter's explanation.

Use the [four responsibilities](architecture.md#1-principles) to find the first difference:

| Symptom | First comparison |
|---|---|
| Unexpected bytes or decoded value | Reference message against the model's Kaitai layout, writer and decoded fields. |
| Missing or excessive capability | Reachable reference caller and version checks against the resolved model rules. |
| Valid frames but wrong result | Reference sequence against integration requests, replies, activation and state updates. |
| Setup cancelled while disconnecting | Compare the reported release and the checkout at the failed operation and its cleanup. A teardown stack does not establish why Bluetooth communication failed. |
| Service works but Studio fails | Compare the same inputs through the Studio contract and service before changing device logic. |

Follow the evidence across boundaries.  If Studio offers an invalid value, check both the editor contract and what
the compiler accepts before deciding where to fix it.  Compare against the resolved model and the
[shared identity policy](architecture.md#31-identity-and-rules), not the declaration alone, and distinguish what the
lamp reported, which rules ran and whether the result is a deliberate deviation.

Use the local Git setting `govee.evidenceRoot` to locate the private guide.  Open its `README.md` locally without
printing the setting or including it in reports.  Use its model index or build directories to locate the reference.
Record coverage gaps; missing evidence does not establish absence.
Derive expectations before consulting earlier conclusions, then reconcile them with older sources and observations.
If the location is unset, inaccessible or ambiguous, request the guide from the operator.  Mark dependent claims
[not traced](#say-what-is-missing); do not substitute a similar model.  Keep reusable navigation updates private and only make them when authorised.

## Identity fundamentals

These characteristics decide every later step.  Settle them for every model before any rule, and test one identity
on each side of every split.

1. **Source.**  For every discovered name form, does the reference use, ignore or require the advertised pair?
   Check each prefix's separator and minimum length, and an advertisement without a pair.  Mirror the reference with
   `protocol_id_names`, `require_named_protocol_id` and `original_controller_names`.  If the lamp reports its pair
   only over BLE, use `Read.PROTOCOL_ID` and test an absent reply.
2. **Admission.**  Follow any product type replacement from parsing to the final scan filter.
   A type restored after acceptance cannot admit a lamp.  Test the same raw advertisement under each relevant
   name with a listed pair, a pair from another route, an unknown pair and no pair.  Check Kaitai's decoded
   fields separately from whether setup offers the lamp and whether an existing entry can send commands.
   Include a name the manifest matches but the handler must reject, then check recovery on a valid advertisement.
3. **List.**  List exactly the IDs the reference registers for the product type, including any type the SKU is
   remapped to.
4. **Routes.**  Name the route on each side of every check that sends a lamp elsewhere: protocol type or code
   threshold, name or version.  Each route has its own writes and reply layouts.
5. **Gaps.**  Test what an unlisted ID and an absent ID resolve to.  Replay carries no Bluetooth names and cannot
   grade 1 or 2.

Metadata can identify a model without proving any command works.  Check whether a firmware update can change the
protocol ID, and resolve conflicts for one identity before generalising to other versions.  Check siblings the
reference handles the same way for existing fixes, and apply each correction to all of them.

## Reference code that counts

**Start with the reference, not a guess.**  Trace what it reads, writes and accepts as confirmation.
Use matching lamp observations for physical results and reachable reference consumers for reference behaviour.
A capture proves the bytes observed, not how they were used.  Our code and tests establish only our behaviour.
Reconcile conflicts for the same identity and action or leave the disputed claim open.  Compare the bytes before calling
anything a match; without evidence, it is [not traced](#say-what-is-missing).  Reachable reference behaviour is enough to implement and test a capability without a lamp or owner
report; report hardware observations separately from software results.

### Say what is missing

Do not write "unchecked": it hides which of these is meant.

| Say | Meaning | Status |
|---|---|---|
| **No limit** | The reference applies none to this value. | A finding |
| **Not traced** | We have not followed the reference to an answer. | Unfinished work; blocks sign-off |
| **Not seen on a lamp** | The reference is traced, but no lamp has shown it. | Acceptable; record it in known problems |

Exhaust the available sources before stopping.  If the deciding step remains unavailable, keep it **not traced**.
Distinguish missing evidence from a demonstrated refusal.  Identify any dependence on external data.
Say what you tried and what you will try next.  Ask the operator only when a real lamp is the only source left.

### Find the active page

For each [identity](#identity-fundamentals) and entry point, establish which page or controller handles the action
and which conditions decide the result.  Account for competing routes and overrides.  A shared helper or a
similar model is insufficient.  Distinguish a proven unreachable route from one not yet traced.

## Scope a comparison

Tabulate what the active page and the lamp's settings pages offer: each setting and diagnostic with its writes,
read domains and selectors, BLE or Wi-Fi, and allowed values, against `vocab.Control` after deriving expectations.  Reuse a
[reachable path](#reference-code-that-counts) only for the same revision, caller conditions, wire format, sequence,
replies and consumers.  Check each identity's selection and overrides, then trace each distinct path once.
Compare in both directions: find missing behaviour from the reference and unsupported behaviour from our callers.

### Prove the outcome

Before editing, record one private row per distinct behaviour: identities and exclusions, action and prior state,
input, revision and source for each deciding step, expected result and a case that distinguishes the alternative.
Use the newest reachable implementation per step.  Label older fallbacks and prove the steps connect; do not
assume continuity across versions.  Keep earlier observations and unresolved conflicts alongside the row.

For replies start with selectors in reference dispatch, classification, consumers and matching captures.
Include default branches.  For each distinct path record separately:

1. Which fields are decoded, ignored or rejected.
2. Which mode is selected, including overrides and fallback to previous state.
3. What is displayed, confirmed, retained, replaced or cleared.
4. What the next action can reuse and what it sends, including when no prior value exists.

A colour payload does not prove static mode.  A mode does not prove a restorable colour or an available control.
Trace the underlying operation even when the interface names or groups actions differently.
For recovery, identify the target before tracing observation, replay and confirmation.  Shared machinery does not
establish identical targets.  Neither a local policy nor an earlier implementation fills a gap in reference evidence.
Mark inapplicable steps with a reason.  A missing link blocks dependent claims, not independent work.

### Check for regressions

For the 10.x rebuild, replay the same discriminating sequence and an unaffected control against the current
checkout and the proposed correction.  Judge both against independently established expectations.
For upgrade investigations, additionally compare the last stable release, the revision
immediately before the original change, its merged result if merged, and the proposed candidate.
Pin revisions and record actual results beside the independent expectation.  Compare public state, retained values and outgoing
bytes, not just commands in the [historical replay](compatibility.md#the-byte-baseline).
Reuse results for identical paths.  If the model or operation did not yet exist, record why that comparison is
inapplicable.  Still check existing shared callers.  All other comparisons are required.
Separate old defects from new losses.  Justify each changed outcome against the evidence, including removed support.
An unexplained difference or missing required comparison blocks sign-off.  Unchanged behaviour alone does not prove correctness.

### Lifecycle and dependencies

Trace setup, normal use and removal separately, including use after reconnect.
For each step, record who sends what to whom (integration-to-lamp BLE, lamp-to-lamp BLE, LAN or cloud),
which action changes the state and how success is confirmed.  Check alternate local routes and fallbacks.
A BLE identification colour does not prove BLE grouping.  A network call for telemetry does not prove a
network dependency.  If a required step relies on a network service with no evidenced BLE alternative,
leave that step out of BLE support and explain why.  Assess already-configured devices independently,
including role restrictions.  If the dependency is unclear, name the missing evidence rather than ruling it out.

## Trace behaviour

### Writes and replies

Before reporting a missing write, follow the opcode through the model's command dispatch in its `.ksy`
and check the selector and allowed values.  A matching query or reply does not prove a write.

For readback, follow the reply dispatch.  Check how the reference handles each field: keeps it raw, clamps it, treats it as zero or nonzero,
ignores it or rejects it.  Kaitai can reject an entire reply over a field the runtime never consumes.

#### How the reference reads a value

Record one of these for every reply field, and copy it: **as reported**, **clamped** (give both ends, or only the
floor), **on only when 1**, **on when not zero**, **ignored**, or **rejects the reply**.  Signed and unsigned bytes
differ above 127, so record that too.

A light's page is everything that reads its replies: the connection reads, the routine refresh, unasked reports and
any parser the page swaps in after connecting.  Two pages can read the same message differently.
Name the messages this light is expected to send.  A general parser that could read another mode does not show that
the light uses it.  List replies for features outside our scope once, as opaque, rather than modelling them.

Give every reply its own type, [separate from the command](architecture.md#what-is-common-and-what-belongs-to-a-model).
Limit a reply value only where the reference rejects it.  Keep unsupported replies opaque;
a shared selector does not establish the same meaning on another model.

A reported speed or scene number alone does not identify rendered content, prove recall without upload or
establish survival across power loss.

### Mode transitions

For each distinct layout, trace entry from another mode, switching, a partial edit, explicit recall and recovery.
Compare selectable ranges separately from the [wire constraints](#writes-and-replies).
Trace where each omitted value comes from, including first use and reconnect.  Exercise the public action at
capability boundaries and compare actual bytes, untouched settings and confirmation with the independent trace.
Include missing replies and refusals.  Reuse cases across identities; test model selection separately.
For changed reply fields, follow a value beyond the user limit through its actual consumers.
Trace partial edits, mode re-entry and Effect Off separately where applicable.
Check which values each action repeats, converts or omits.  Do not infer a write from a read.

### Effect capabilities

Name the action the evidence proves for the selected identity: create, edit, import, play or read back.
To claim users can create an effect, trace **New → available editor → Apply** or the equivalent path.
An import compatibility list alone does not prove that the editor offers the effect.

Distinguish a **user-shared effect** from a **guide import**. For code reuse, say which models use the
same editor. Avoid “shared” on its own.

### Uploads and activation

Applying an authored effect, a user-shared effect or a guide import may use different wire forms.  Record which
entry point selects each form, and model only paths the integration supports.
For saved effects, trace the stored destination through both upload and activation.  Check a non-default slot
in the emitted frames before treating a fixed destination from a sharing path as a playback requirement.
Establish the selected upload path, including defaults and overrides, for each entry point.
Where two parsers or paths check different acknowledgement bytes, test opposing values at both offsets in otherwise
valid replies; they must reach opposite decisions.  Neither a refusal nor a missing reply may start playback.
Verify the upload prefix independently of the activation destination.
Trace each editor separately from others on the same light: a dedicated controller can supply its own activation
even when other saved effects require a destination.  For controller remaps, compare product-type registration with
the original SKU fallback before choosing an upload transport.
A matrix's editable rows and columns need not match either its emitter or segment count.  Check row order,
per-layer lengths, empty cells and frame timing independently.  Distinguish an encoded field from a user control:
a byte per layer may be adjusted only through a shared setting.  Trace both ends of each slider through the
selected caller; one end can encode a different behaviour, such as Still.  Compare the displayed duration, stored
milliseconds and uploaded bytes after rounding.  Check frame duration separately from motion speed and distinguish a
local preview from a lamp activation.
Speed is a unitless byte the lamp interprets.  Never show or imply a time for it without measurements from that lamp;
a preview may scale with it only as a relative pace.  Do not turn a protocol detail into a question for the user:
first find how the reference fills it in.

### Tracing preset ownership

1. Start with the vocabulary and the route.  For a layered preset, find where the model selects its recipe,
   how its light count reaches the builder, and which route uploads and starts the result.
2. Find the nearest implementation.  The ordinary RGBIC layered recipe is one reusable menu: a model explicitly
   selects it and it resolves at that model's light count.  Reuse it when the whole contract matches.
3. Follow consumers and tests before sharing a smaller piece.  Trace a fresh Studio draft through offline
   create/update, then follow an expanded saved record through reopen and apply.  Check model byte records
   for what the lamp receives; the Studio contract tests show what can be saved without a lamp.
4. Compare what can vary independently.  Offering a menu does not itself grant BLE upload.  Normal templates
   bypass free-form fitting and resolve at the current light count; grouped seeds select editor families and keep their saved geometry.  Compare the upload and final selector separately before and
   after saving: a draft and its saved variant can start different scenes, and an editor can start its own
   scene in both workflows.  Applying still requires the target's grant and compatible geometry.  Share identical pattern construction, not either menu's choices.

## Test cases

Run the affected cases while iterating.  Follow the [independent review sequence](#independent-review)
and [integrated checks](../CONTRIBUTING.md#development).  After a correction, rerun the checks it
can invalidate.  Reconcile the release gaps, master count and per-model rows in [compatibility](compatibility.md)
against the integrated tree, not the branch that started the migration.

### Choosing regression cases

Use counterexamples that distinguish plausible implementations:

- Follow both branches of a feature check.  A false result can select a different editor rather than
  disable the feature.  A setting that skips its own read may use a reply fetched at connection time.
- Test confirmation through a complete apply, not just a decoded reply.  An invalid reply is not evidence for a
  setting, and a write acknowledgement cannot repair it.  Compare only the channels the identity writes.
- Distinguish a field in a video mode packet from a separately readable setting, and check version axes against
  their exported identities.
- Trace the notification listener separately from the query and the setting.  An unsolicited report must not
  satisfy a pending query.
- Separate the installation action, reported light count and logical sections, and test counts that expose
  rounding.  Include both ends of the reference's selectable lengths and one count past them.
  An accepted mask bit does not prove a readable section.
- Witness an opt-in on the registered model, unmodified.  A shared test that patches a flag onto a fixture
  proves the shared path, not that the model enables it.
- Compare the catalogue body and its speed metadata separately.
- Test reply ranges and flags at and just beyond the write boundary, using the actual reply layout, not a write
  with a different header.  Test unknown selectors through the reached fallback and verify that the write
  boundary still holds.  Where status is required, exercise the initial command and reconnect.
- When colour writers share a frame layout, use a Kelvin value with a non-white tint to distinguish the direct
  RGB from the companion RGB. Resolve the identity through its advertised name and pair before comparing bytes.
  Follow the selected control's arguments into the writer.  A colour picker can supply an explicit tint where
  a separate illumination control uses the default.  Test the literal bytes, not values from the converter under test.
- Trace an editor choice through the catalogue lookup, its own serialiser, the upload and activation separately;
  a sharing command does not establish what the editor sends.
- Test a transition, not just its final state.
- For connection reads, identify the consumer and transport separately for setup and normal control.
- For signed temperature layouts, compare positive, zero and negative inputs through display and applicable mode changes.
- Compare bare Movie/Game entry from a recognised non-video mode with switching during playback.
- **Inline video:** test the inline zone bytes and the separate zone query independently, including a missing
  separate reply and partial edits.
  Test both first use and re-entry after static RGB: the same non-video reply can follow different video histories.
  Use non-default saturation and capture region and check all inline fields on the wire.
  Check re-entry after optional version reads go silent, after a reported revision change, and from a profile with every setting omitted.
  Drop only the first reply on each connection and check which controls remain available without a cached version.

### Triage historical replay

Group replay failures by controller and first differing operation.  Trace one representative failure per group
before changing expectations.  A wrong controller can change brightness, Kelvin limits and every effect route at
once.  Keep unregistered fallback identities separate from registered ones.

## Independent review

Derive expected successes and refusals from [reference evidence](#reference-code-that-counts), not from the implementation under test.
Check the user-visible result as well as the messages.  Historical replay protects upgrades, not protocol accuracy.

In every mode, review each distinct behaviour once across its callers, including each model's selection.
Use an independent person or a fresh read-only agent.  Give only the question, identities, inputs and source
navigation first.  Withhold our implementation, schemas, tests, known problems, contracts, compatibility notes
and earlier conclusions until the reviewer has returned their own
[outcome rows](#prove-the-outcome) with deciding sources and gaps.  Navigation summaries are not independent evidence.
Then provide the exact candidate SHA or fixed snapshot including new files.  Add selectors found only in our
schemas or callers and require evidence for them too.  Compare both accounts with the
[regression results](#check-for-regressions).  Resolve disagreements at the deciding step, not by majority vote.
Reopen every dependent row if a shared premise fails.  Report covered and outstanding paths even with no findings.
Review directly; do not invoke another model workflow.  No edits, devices or external actions.  Independently verify the
[identity fundamentals](#identity-fundamentals), selected route, version boundaries, bytes, replies, confirmation,
controls and effect starts against the model, schema and shared paths.
Challenge each claim with a counterexample.  Look for missing and excessive grants and tests that merely repeat the implementation.
Report identity, user impact, evidence, integration location and a discriminating test for each mismatch to the author.
Keep exact private locations in the private review only.  Separate unverified areas from defects; lack of findings is not
hardware confirmation.  If independent verification is impossible, report the missing evidence and block sign-off.
Record release-blocking findings against shipped or merged work in [release holds](known-problems.md#release-holds)
with affected scope and clearance criteria.  For read-only reviews report the required entry to the maintainer.
