---
name: govee-model
description: Add, repair, affirm or assess Govee BLE models against reachable reference behaviour.
license: MIT
---

# govee-model

Follow [AGENTS.md](../../../AGENTS.md) throughout the requested scope.
Use firmware, hardware and protocol IDs when known.  Compare the checkout; verify release claims separately against the published tag.

For a bare SKU absent from the checkout, proceed with `add`.  Introduce the new model in plain language:
give its product name, physical layout and what users can do with it before discussing protocol decisions.
Use the same verified description in the model's Kaitai documentation.
Respect explicit read-only requests.  Ask about scope only when the request and checkout leave it ambiguous.

- `add <SKU>`: implement the [whole in-scope model](../../../docs/models.md#approval-boundaries) from
  [reference evidence](../../../docs/evidence.md#reference-code-that-counts) without waiting for owner testing.  Check the
  [byte baseline](../../../docs/compatibility.md#the-byte-baseline) before editing and follow
  [support policy](../../../CONTRIBUTING.md#support-status).
- `repair <SKU>`: trace the reported operation, prerequisites and affected callers to the first discrepancy.
- `affirm <SKU>`: assess the whole model read-only, including review.  Report rather than fix.
- `assess <scope>`: compare existing models by distinct behaviour across the requested identities.
  Fix confirmed defects and consolidate equivalent implementations.

## Compare and act

1. [Scope the comparison](../../../docs/evidence.md#scope-a-comparison) from device-list registration.
   Registration starts the investigation.  If the owner's protocol ID is unknown, trace every registered route
   through the reference to its selection conditions, commands and replies.  Do not wait for the owner to identify a route.
   Follow [the evidence guide](../../../docs/evidence.md#evidence-for-each-part) for each applicable capability.
   Tabulate reachable Settings & Diagnostics against `vocab.Control`: writes, read domains/selectors, BLE or Wi-Fi and allowed values.
   Apply the model-specific feature check in that guide before proposing a new control or excluding a feature.
2. Compare the declaration, schema and callers.  Match each reference check to one rule.
   Check [mode transitions](../../../docs/evidence.md#mode-transitions) before and after changes.
   Trace [effect capabilities](../../../docs/evidence.md#effect-capabilities) and [preset ownership](../../../docs/evidence.md#tracing-preset-ownership).
3. Use the [approval table](../../../docs/models.md#approval-boundaries) before asking about a change.
   For fixes, reproduce defects with a failing test.
   Prefer model data and schema; remove unrouted domains alongside rule fixes.
   Treat [checker failures](../../../docs/models.md#done) as evidence alarms.
4. Require [independent protocol review](../../../docs/evidence.md#independent-review).
   One reader may also cover [change review](../../../CONTRIBUTING.md#review-and-change-design).
5. [Review what the work taught us](../../../AGENTS.md#improve-the-process-as-you-go) before final checks.
   For changes, update the user instructions for changed controls and entry points, including other models
   sharing the editor.  Record any requested owner observation with the issue number in the commit or approved PR
   so it survives a bundled release.  Run [integrated checks](../../../CONTRIBUTING.md#development), commit locally
   using conventional commits and continue through the authorised [deployment stage](../../../CONTRIBUTING.md#from-a-local-change-to-a-release-candidate).

## Report at handoff

Lead with what users can do.  Separate verified behaviour from what remains untested and why.
Describe new support as an addition, not a defect.  Reserve defect findings for evidenced mismatches.
Report affected identities and shared changes.  Partial coverage is not sign-off.
If blocked, explain what you tried, why it cannot proceed and what the gap prevents.
When operator input is necessary, ask the specific question with a recommendation and its consequences.
Otherwise continue approved work under [AGENTS.md](../../../AGENTS.md#continue-through-the-approved-scope).
Document deviations in a labelled rule and [known problems](../../../docs/known-problems.md).
