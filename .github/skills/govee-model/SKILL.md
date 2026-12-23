---
name: govee-model
description: Investigate, assess, repair or add Govee BLE models against reachable reference behaviour.
license: MIT
---

# govee-model

Follow [AGENTS.md](../../../AGENTS.md) through the [requested stage](../../../CONTRIBUTING.md#from-a-local-change-to-a-release-candidate).
Use firmware, hardware and protocol IDs when known.  Compare the checkout; verify release claims separately against the published tag.

For a bare SKU absent from the checkout, proceed with `add`.  Introduce the new model in plain language:
give its product name, physical layout and what users can do with it before discussing protocol decisions.
Use the same verified description in the model's Kaitai documentation.
Respect explicit read-only requests.  Ask about scope only when the request and checkout leave it ambiguous.

- `add <SKU>`: implement the [whole in-scope model](../../../docs/models.md#approval-boundaries) from
  [reference evidence](../../../docs/evidence.md#reference-code-that-counts) without waiting for owner testing.  Follow
  [model policy](../../../CONTRIBUTING.md#adding-a-model).
- `investigate <issue or SKU>`: read-only.  Trace the reported operation to its cause and establish validity.
- `assess <scope>`: read-only.  Review every distinct behaviour across the requested identities, including
  the whole model for a SKU without a narrower scope.
- `repair <scope>`: investigate and correct confirmed defects across affected callers.

## Compare and act

1. Check the [byte baseline](../../../docs/compatibility.md#the-byte-baseline) before editing.  Settle the
   [identity fundamentals](../../../docs/evidence.md#identity-fundamentals), find the
   [active page](../../../docs/evidence.md#find-the-active-page) and [scope the comparison](../../../docs/evidence.md#scope-a-comparison),
   including its feature check before proposing a new control or excluding a feature.  If the owner's protocol ID is
   unknown, trace every registered route through the reference to its selection conditions, commands and replies.
   Do not wait for the owner to identify a route.
2. [Prove the outcome](../../../docs/evidence.md#prove-the-outcome) before proposing a change.
   Compare the declaration, schema and callers against the trace and [implementation contracts](../../../docs/model-contracts.md).
   Check [mode transitions](../../../docs/evidence.md#mode-transitions) before and after changes.
   Trace [effect capabilities](../../../docs/evidence.md#effect-capabilities) and [preset ownership](../../../docs/evidence.md#tracing-preset-ownership).
3. Use the [approval table](../../../docs/models.md#approval-boundaries) before asking about a change.
   For fixes, reproduce defects with a test that fails without the fix.
   Prefer model data and schema; remove unrouted domains alongside rule fixes.
   Treat [checker failures](../../../docs/models.md#done) as evidence alarms.
4. Obtain [independent expectations](../../../docs/evidence.md#independent-review) before showing the reviewer the change.
   For changes, [check for regressions](../../../docs/evidence.md#check-for-regressions) against those expectations.
   One reader may also cover [change review](../../../CONTRIBUTING.md#review-and-change-design).
5. [Review what the work taught us](../../../AGENTS.md#improve-the-process-as-you-go) before final checks.
   For changes, update the user instructions for changed controls and entry points, including other models
   sharing the editor.  Record any requested owner observation with the issue number in the commit or approved PR
   so it survives a bundled release.  Run [integrated checks](../../../CONTRIBUTING.md#development), commit locally
   using conventional commits and continue through the requested stage.

## Report at handoff

Lead with what users can do.  Separate verified behaviour from what remains untested and why.
Describe new support as an addition, not a defect.  Reserve defect findings for evidenced mismatches.
Report affected identities and shared changes.  Partial coverage is not sign-off.
If blocked, explain what you tried, why it cannot proceed and what the gap prevents.
Otherwise continue approved work under [AGENTS.md](../../../AGENTS.md#continue-through-the-approved-scope).
