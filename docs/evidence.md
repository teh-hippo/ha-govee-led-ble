# Model evidence

## Start here

What did the user do, what happened, and what would distinguish the likely explanations?
Start at the first difference between the expected and observed behaviour.
An error during cleanup may not explain the original failure.

The private guide is `README.md` under the local Git setting `govee.evidenceRoot`.
Keep the location and source material private.  Ask for the guide if it is unavailable.
Use its route index for navigation and its behaviour catalogue for versioned claims and counterexamples.
Search the SKU and operation in closed issues, [compatibility](compatibility.md) and [known problems](known-problems.md)
before changing an existing route.  Record the previous decision and a case that distinguishes it from the new one.

## Reference code that counts

Compare discovery, setup and later advertisements with the same name and manufacturer data.
Keep advertised IDs (`protocol_ids`), the last query result (`queried_protocol_id`), the selected ID
(`selected_protocol_id`) and the rules actually used (`effective_protocol_id`) separate in diagnostics.
An unlisted ID can select a different rule.  A registration alone does not prove a light-control route.

Use the newest version you can trace for each behaviour.  A catalogue entry does not establish which protocol versions are registered.
The reference shows what it implements, a capture shows what travelled over the wire, and a lamp can show the physical result.
Our implementation and tests show what we do, not what the lamp requires.

### Identity fundamentals

Which controller handles this action?  The same SKU can take different paths depending on its advertised name,
protocol, versions or stored settings.  Distinguish what the lamp reported from what was configured or inferred.
See [identity and rules](architecture.md#31-identity-and-rules).

### Find the active page

Follow the action to the controller selected for that identity, including any overrides.
A matching helper, catalogue entry or similar model is a lead, not proof.
Distinguish Bluetooth behaviour from steps that depend on another transport.

When two pages accept the same identity, trace the home action through its registered destination to the callback
that schedules the operation.  A version check on the other page does not establish a restriction here.
For paged reads, follow the selected controller's count back to its initial value, overrides and fallback.
For example, H617C has 30 physical lights but reads 15 sections in five pages of three.
Check the reported length separately from the settings menu.  Exercise zero, a partial section and the first
page beyond the largest selectable installation.  Check both the page calculation and the schema that accepts the query.

### When a shared implementation is missing

A missing definition is a gap in the available evidence, not proof that the action is unsupported.
Before marking an operation blocked:

1. Start from the active caller.  Follow the selected override, inherited defaults and callback registrations
   across modules.  Check that the available material contains implementations, not just declarations.
2. If the current route stops at a declaration, find the newest complete version of that path.
   Match the caller, selection conditions, arguments, reply layout and consumer against the current route.
   Check for a changed override or an earlier return that would invalidate the comparison.
   Record which links each version establishes.  Do not carry a conclusion across a conflicting link.
3. Trace initialisation, reconnect, mode entry and explicit reads separately.
   For writes, distinguish acknowledgement, cached updates and independent readback.
   A missing automatic read does not rule out a deliberate Home Assistant confirmation query.
   Follow cached values through an unrelated edit, mode exit and re-entry, reconnect and identity change.
4. Record the resolved behaviour once for all matching routes.
   If a link still cannot be established, name the exact missing decision, the alternatives checked and
   what observation would distinguish them.  Keep unrelated operations moving.

## Scope a comparison

Compare the resolved model with the active controller in both directions: what is missing and what do we offer without support?
Trace shared behaviour once and check which identities select it.

### Compare operation inventories

Start with the reference, including actions **absent** from the checkout.  For a new model, do this before writing
`describe`.  Record the SKU, identity predicate and provenance, action, target, starting state, selected controller,
parameters, write sequence, replies, failures, expected visible result and evidence location/version.
Keep an explicit exclusion when a neighbouring model takes a different route.
An independent reader should derive expectations without seeing the proposed verdict.

From the repository root, in the development environment:

```sh
python -m scripts.model_audit H6008 --summary
python -m scripts.model_audit H6008
python -m scripts.model_audit H6008 --compare "$private_claims"
```

Start with `--summary`: one row per operation with the variants that offer it.  Omit SKUs for the fleet.
The inventory lists implementation obligations, not proof of support.  One row can hide many values:
`light:music` covers every programme, setting and reply, so compare those before closing it.
The first column is a fingerprint, not a Git revision.  It covers that model's folder, shared integration code and
Studio source, including local edits.  Editing another model leaves it unchanged.  A variant is a distinct
declaration, **not** a controller count.  Its sample is protocol, advertised flag, BLE firmware and hardware,
then Wi-Fi firmware and hardware.  `-` means absent.  `registered_ids` lists the whole model's declared pairs,
not the pairs proved to select that sample.  Check all aliases and boundary cases separately, including
missing, unfamiliar and queried identities, installed geometry and saved state.  They can collapse to one row.
The inventory expands palette family/style choices, whole-light brightness ranges and section report
source, layout, width and colour policy.  Group investigations by the operation being checked, not a
different shared feature.  Check actual page requests and geometry guards separately.  Expand other menus
into their selectable values and each operation into success, rejection and interrupted paths
in the linked evidence.  A row cannot close while any of those cases is open.

For comparison, align the independent expectations with the implementation keys.  Set `private_claims` to a
private, headerless TSV with six fields per row: fingerprint, SKU, variant number, operation, verdict, evidence key.
Use a distinct non-colliding key for an expected identity or operation absent from the inventory.
Do not manufacture expectations by copying the generated list.  Retain actual-only rows for investigation.
For example, if independent evidence establishes Breathe in both editors, look for
`design:palettes:palette:5/0` and `design:palettes:palette_combined:5/0`.  A parent editor row cannot cover either.

| Verdict | Meaning |
|---|---|
| `reused` | Same independently established behaviour, with this member's dispatch and parameters verified. |
| `distinct` | Independently established member-specific behaviour, verified through the consumer. |
| `missing` | Expected key has no implementation row.  Generated by comparison. |
| `unsupported` | An implemented route has positive evidence against it. |
| `unresolved` | Evidence is missing or conflicting, or the row has not been assessed. |

Comparison exits 1 for gaps and 2 for invalid rows, including stale fingerprints and duplicate keys.
Exit 0 establishes key coverage only.  It cannot prove completeness of the independent inventory or verify evidence.
For each key keep protocol and implementation verdicts separately, with schema or non-schema owner, caller,
counterexample and dependencies.  Only mark a model reconciled when both agree on the same revision.
After a change, regenerate the inventory, remap by identity and behaviour rather than row number, and reopen
affected members and consumers.  Never just replace the fingerprint.
Freeze production code while readers work.  Batch corrections after joining their independent findings.
Keep the reference version separate from the production fingerprint.  Carry a finding forward only after
checking its dependencies against the diff, including shared defaults and consumers.
Before reversing a fix, recover the case that motivated it and compare both outcomes on that identity
and the new counterexample.  Record what changed in the evidence and which decision it supersedes.
If the two cases still conflict, keep the released behaviour and mark the decision unresolved.
Matching operation names are a search aid, not proof of shared behaviour.  Split the trace wherever the
selector, parameters, reply handling or consumer differs.
When a shared reader calls a version service, check which implementation handles the model and which
predicate returns first.  A firmware threshold in a fallback does not govern a route that returns earlier.

For example, [#931](https://github.com/teh-hippo/ha-govee-led-ble/issues/931) requires crossing protocol and
hardware.  A writer and reader using the same wrong scale can round-trip every percentage.
On H6008, follow `EE 20` through `notify` to brightness state: a different parser name is not a missing operation.
For a shared palette, check Single and Multi separately, including the first unsupported effect and colour count.

### Prove the outcome

Look for a counterexample.  Prefer evidence that would distinguish two plausible explanations.
Missing evidence does not establish lack of support.  If sources disagree, say which claims remain unresolved.

### Writes and replies

Follow writes and replies independently.  Sending a command, receiving an acknowledgement and observing the resulting state are different events.
An unsolicited report may update state without answering a pending query.

#### How the reference reads a value

Follow the value to its consumer.  Check how it handles signs, limits, flags and unknown values.
Apply input limits to replies only if the reader does too.

### Mode transitions

What changed, what was retained and what can be restored?
Consider the starting state, especially when an edit omits a value or the lamp reconnects.
A displayed colour need not be a reported colour.

### Effect capabilities

Creating, importing, uploading, starting and reading back an effect are separate capabilities.
An effect number alone does not identify the uploaded content.

### Tracing preset ownership

Follow the selected recipe from the editor to activation.  Check which settings are saved and which the
lamp's current configuration supplies.  See [model contracts](model-contracts.md) for implementation details.

## Check for regressions

For upgrade issues, choose revisions that distinguish a regression from an existing defect.
[Historical replay](compatibility.md#the-byte-baseline) shows what changed, not which behaviour is right.

## Independent review

When [independent review](../CONTRIBUTING.md#review-and-change-design) is needed, a second reader derives the
expected result from the evidence rather than the proposed fix.  Check where that expectation applies.
Resolve disagreements at the step that decides the outcome.  Say what remains uncertain and which conclusions depend on it.
Follow any specific [release holds](release-candidates.md#release-holds).
