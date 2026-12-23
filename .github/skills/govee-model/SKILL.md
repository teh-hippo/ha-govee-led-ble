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

Use [model evidence](../../../docs/evidence.md) to check the claim and challenge assumptions.
If the protocol ID is unknown, investigate the possible routes rather than waiting for the owner.
Compare reachable behaviour with the [model contracts](../../../docs/model-contracts.md) and affected callers.

Prefer model data and schemas.  Respect [approval boundaries](../../../docs/models.md#approval-boundaries).
Update user guidance when controls change and follow the [review guidance](../../../CONTRIBUTING.md#review-and-change-design).

## Report at handoff

Lead with what users can do.  Separate verified behaviour from what remains untested and why.
Describe new support as an addition, not a defect.  Reserve defect findings for evidenced mismatches.
Report affected identities and shared changes.  Partial coverage is not sign-off.
If blocked, explain what you tried, why it cannot proceed and what the gap prevents.
Otherwise continue approved work under [AGENTS.md](../../../AGENTS.md#continue-through-the-approved-scope).
