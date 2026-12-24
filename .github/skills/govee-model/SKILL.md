---
name: govee-model
description: Investigate, assess, repair or add Govee BLE models against reachable reference behaviour.
license: MIT
---

# govee-model

Identify the controller for the requested action.  Verify release claims against the published tag, not the checkout.

For a bare SKU absent from the checkout, proceed with `add`.  Introduce the new model in plain language:
give its product name, physical layout and what users can do with it before discussing protocol decisions.
Use the same verified description in the model's Kaitai documentation.

- `add <SKU>`: implement the [whole in-scope model](../../../docs/models.md#approval-boundaries) from
  [reference evidence](../../../docs/evidence.md#reference-code-that-counts) without waiting for owner testing.  Follow
  [model policy](../../../CONTRIBUTING.md#adding-a-model).
- `investigate <issue or SKU>`: read-only.  Distinguish the reported symptom from its possible causes.
- `assess <scope>`: read-only.  Review every distinct behaviour across the requested identities, including
  the whole model for a SKU without a narrower scope.
- `repair <scope>`: investigate and correct confirmed defects across affected callers.

## Build or audit a compositional declaration

1. Start with the [evidence guide](../../../docs/evidence.md#start-here) and the private route index it points to.
   Search closed issues and released behaviour as well as open reports.  Record the example that would disprove the proposed route.
2. Derive the **protocol inventory** from reachable actions before looking at the implementation inventory.
   Include exclusions, different entry points and failure behaviour.  Reuse navigation freely; reuse a conclusion
   only after proving the same dispatch, parameters and reply consumer for this identity.
   Before declaring a route blocked, [retry missing shared implementations](../../../docs/evidence.md#when-a-shared-implementation-is-missing).
3. For `add`, compose [typed declarations](../../../docs/models.md#layout-of-__init__py) from those facts.
   For `assess` or `repair`, generate the [operation comparison](../../../docs/evidence.md#compare-operation-inventories).
   Follow each operation through HA or Studio to the user-visible result.  A narrow investigation need not audit unrelated operations.
4. Reconcile the two inventories on one source fingerprint.  Record shared findings once, member differences
   separately and unresolved claims explicitly.  Update the owning evidence entry when a counterexample changes it.
   Read-only work returns proposed corrections, not edits.  Report partial coverage as partial.

## Compare and act

Use [model evidence](../../../docs/evidence.md) to check the claim.
If the protocol ID is unknown, trace the routes the model can actually select.
Compare reachable behaviour with the [model contracts](../../../docs/model-contracts.md) and affected callers.

Prefer model data and schemas.  Respect [approval boundaries](../../../docs/models.md#approval-boundaries).
Update user guidance when controls change and follow the [review guidance](../../../CONTRIBUTING.md#review-and-change-design).

Describe the user impact and affected identities.  Distinguish confirmed defects from gaps in evidence.
