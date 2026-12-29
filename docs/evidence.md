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

Behaviour is proven against the reference alone.
A capture or a real lamp can lead you to our mistake.  It never proves a model done and never casts doubt on the reference.
Our implementation and tests show what we do, not what is right.

Compare discovery, setup and later advertisements with the same name and manufacturer data.
Diagnostics show the advertised name and ID (`advertised`) and the decision they select (`decision`).
A registration or catalogue entry alone does not prove a light-control route.
Use the newest version you can trace for each behaviour.

### When a lamp seems to disagree

We have made a mistake, in one of three places:

- **Which lamp we think it is:** its name, protocol ID, firmware and hardware, and the page the reference opens for them.
- **What we send:** the bytes, their order and timing, and what the reference sends before them.
- **How we read the reply:** its layout, signs, limits and flags.

Find the mistake.  Until then, record what is unexplained.

### Identity fundamentals

Which controller handles this action?  One SKU can take different paths depending on its name, protocol ID or versions.
See [identity and rules](architecture.md#31-identity-and-rules).

### Find the active page

Follow the action to the controller selected for that identity, including any overrides.
A matching helper, catalogue entry or similar model is a lead, not proof.
Distinguish Bluetooth behaviour from steps that depend on another transport.

When two pages accept the same identity, trace the home action through its registered destination to the callback
that schedules the operation.  A version check on the other page does not establish a restriction here.
For paged reads, follow the selected controller's count back to its initial value, overrides and fallback.
The number of physical lights, reported sections and sections per page can all differ.
Exercise zero, a partial section and the first page beyond the largest selectable installation.

### When a shared implementation is missing

A missing definition is a gap in the available evidence, not proof that the action is unsupported.
Before marking an operation blocked:

1. Start from the active caller.  Follow the selected override, inherited defaults and callback registrations
   across modules.  Check that the available material contains implementations, not just declarations.
2. If the current route stops at a declaration, find the newest complete version of that path.
   Match the caller, selection conditions, arguments, reply layout and consumer against the current route.
   Check for a changed override or an earlier return.  Record which links each version establishes, and do not carry
   a conclusion across a conflicting link.
3. Trace initialisation, reconnect, mode entry and explicit reads separately.
   For writes, distinguish acknowledgement, cached updates and independent readback.
   Follow cached values through an unrelated edit, mode exit and re-entry, reconnect and identity change.
4. If a link still cannot be established, name the exact missing decision, the alternatives checked and
   what observation would distinguish them.  Keep unrelated operations moving.

## Scope a comparison

Compare the resolved model with the active controller in both directions: what is missing and what do we offer without support?
Trace shared behaviour once and check which identities select it.

### Compare operation inventories

Start with the reference, including actions **absent** from the checkout.  For a new model, do this before writing `describe`.
For each operation, record the identity that selects it, what is sent, what is read and where the evidence is.
Keep an explicit exclusion when a neighbouring model takes a different route.

What we offer is not proof it is right; compare each selectable value, setting and reply.
A menu that allows a value does not prove it can be sent: check the limits applied when sending.
Trace each feature of a page separately.  A page can replace one and share the rest.
When the reference keeps one settings table for many models, compare it with every model at once.  A difference is a lead:
the model's page may replace that setting.

Before reversing a fix, find the case that motivated it and test both.  Follow the reference and record the case in the PR.
When a shared reader calls a version service, check which implementation handles the model and which
predicate returns first.  A firmware threshold in a fallback does not govern a route that returns earlier.

Vary protocol ID, firmware and hardware independently.  A writer and reader that share a mistake still agree
with each other, so take expected test bytes from the reference, never from our output, and check byte order
in the helper that writes each number.  A different name is not a missing operation: follow the value.
Lamps can share a command but name its values differently: check each lamp's names, not only the packet layout.
For editors, check each authoring mode separately, including the first value beyond its limits.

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

### Effects

Creating, importing, uploading, starting and reading back an effect are separate capabilities.
An effect number alone does not identify the uploaded content.
Follow the selected recipe from the editor to activation.  Check which settings are saved and which the
lamp's current configuration supplies.

## Check for regressions

For upgrade issues, choose revisions that distinguish a regression from an existing defect.
[Historical replay](compatibility.md#the-byte-baseline) shows what changed, not which behaviour is right.
