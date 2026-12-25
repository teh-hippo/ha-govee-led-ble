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
The number of physical lights, reported sections and sections per page can all differ.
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
python -m scripts.model_audit <SKU> --summary
python -m scripts.model_audit <SKU>
python -m scripts.model_audit <SKU> --compare "$private_claims"
```

Start with `--summary`: one row per operation with the variants that offer it.  Omit SKUs for the fleet.
The inventory lists what we offer, not proof that it is right.  One row can hide many values,
so compare each selectable value, setting and reply before closing it.
Different identities can share a variant.  Check missing, unfamiliar and queried IDs separately.

When the reference keeps one settings table for many models, compare that table with every model at once.
A difference is a lead: the model may use another product type, or its page may replace that setting.
Trace each feature of a page separately.  A page can replace one and share the rest.

Record the compared example with each verdict.  Recheck a verdict when anything it depends on changes.
`--compare` checks a private TSV of fingerprint, SKU, variant, operation, verdict and evidence key.
A clean comparison means every row has a verdict, not that the verdicts are right.

Before reversing a fix, find the case that motivated it and test both.
If they still conflict, leave the behaviour unchanged and mark it unresolved.
When a shared reader calls a version service, check which implementation handles the model and which
predicate returns first.  A firmware threshold in a fallback does not govern a route that returns earlier.

Vary protocol ID, firmware and hardware independently.  A writer and reader that share a mistake still agree
with each other, so compare each with the reference.  A different name is not a missing operation: follow the value.
Lamps can share a command but name its values differently: check each lamp's names, not only the packet layout.
A capture from one lamp proves only that lamp.
For editors, check each authoring mode separately, including the first value beyond its limits.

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
