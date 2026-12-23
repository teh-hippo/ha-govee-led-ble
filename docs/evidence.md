# Model evidence

## Start here

What did the user do, what happened, and what would distinguish the likely explanations?
Start at the first difference between the expected and observed behaviour.
An error during cleanup may not explain the original failure.

The private guide is `README.md` under the local Git setting `govee.evidenceRoot`.
Keep the location and source material private.  Ask for the guide if it is unavailable.

## Reference code that counts

Use the newest reachable reference for the behaviour in question.  Say when you rely on an older version.
The reference shows intended behaviour, a capture shows what travelled over the wire, and a lamp can show the physical result.
Our implementation and tests show what we do, not what the lamp requires.

### Identity fundamentals

Which controller handles this action?  The same SKU can take different paths depending on its advertised name,
protocol, versions or stored settings.  Distinguish what the lamp reported from what was configured or inferred.
See [identity and rules](architecture.md#31-identity-and-rules).

### Find the active page

Follow the action to the controller that actually runs, including any overrides.
A matching helper, catalogue entry or similar model is a lead, not proof.
Distinguish Bluetooth behaviour from steps that depend on another transport.

## Scope a comparison

Compare the resolved model with the active controller in both directions: what is missing and what do we offer without support?
Trace shared behaviour once and check which identities select it.

### Prove the outcome

Look for a counterexample.  Prefer evidence that would distinguish two plausible explanations.
If the evidence conflicts, narrow the claim.  Not traced, not supported and not verified on hardware mean different things.

### Writes and replies

Follow writes and replies independently.  Sending a command, receiving an acknowledgement and observing the resulting state are different events.
An unsolicited report may update state without answering a pending query.

#### How the reference reads a value

Follow the value to its consumer.  Check how it handles signs, limits, flags and unknown values.
Do not impose a control's input limits on a reply.

### Mode transitions

What changed, what was retained and what can be restored?
Consider the starting state, especially when an edit omits a value or the lamp reconnects.
A displayed colour need not be a reported colour.

### Effect capabilities

Creating, importing, uploading, starting and reading back an effect are separate capabilities.
An effect number alone does not identify the uploaded content.

### Tracing preset ownership

Follow the selected recipe from the editor to activation.  Ordinary RGBIC presets use the model's light count.
Normal templates resolve at the current count; grouped seeds keep their saved geometry.
See [model contracts](model-contracts.md) for implementation details.

## Check for regressions

Compare the affected behaviour with a useful control.  For upgrade issues, choose revisions that distinguish a regression from an existing defect.
[Historical replay](compatibility.md#the-byte-baseline) shows what changed, not which behaviour is right.

## Independent review

An independent reviewer should derive the expected result from evidence, not from the proposed fix.
Resolve disagreements at the step that decides the outcome.  Say what remains uncertain and which conclusions depend on it.
Follow any specific [release holds](known-problems.md#release-holds).
