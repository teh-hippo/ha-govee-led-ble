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
- `assess <scope>`: read-only.  Review the whole model for a SKU without a narrower scope.
- `repair <scope>`: investigate and correct confirmed defects across affected callers.

## Work through one model at a time

Finish one model, or a group proved to share a page, before starting the next.  Save findings as you go.
Start with the [evidence guide](../../../docs/evidence.md#start-here) and its private route index.
Write down what the reference does before reading our declaration.  Cover these in order:

1. **Page.** Find the page the reference opens for each listed protocol ID and firmware range.
   Different versions can open different pages.
2. **Replies.** For each reply the page reads, decode a sample with our code and compare every field.
   Include unsolicited reports and fields we drop.
3. **Commands.** Compare the bytes sent for every control, effect and upload the page offers.
4. **Limits.** Compare version checks, menus and ranges.
5. **Recovery.** List what the page reads on connect, polls and listens for, and check we do the same.
   Then follow our Effect Off, reconnect, reload and interrupted upload with those replies.

Call an item matching only after comparing what is sent or decoded on both sides.
Expand every branch of a support check: it can be true for a whole product type.
The same version check can still select the wrong format.  Check each listed protocol ID.
An existing test shows what we do, not that it is right.

Then [list what we offer that the reference lacks](../../../docs/evidence.md#compare-operation-inventories), and the reverse.
What we offer and the reference lacks is a defect: remove it.
What the reference offers and we lack is a defect: implement it, unless it is a
[repository non-goal](../../../CONTRIBUTING.md#repository-non-goals).
An untraced route is unfinished: report the missing link; never mark it matching.
For `add`, compose [typed declarations](../../../docs/models.md#layout-of-__init__py) from these facts.
Before calling a route blocked, [retry missing shared implementations](../../../docs/evidence.md#when-a-shared-implementation-is-missing).
Anything you did not reach leaves the model unfinished; name it.
Read-only work returns proposed corrections, not edits.

## When a model is done

A model is done only when all of these hold for every listed protocol ID, firmware range and hardware range:

1. Every reachable route is traced on both sides and matches.
2. We offer nothing the reference lacks.
3. Every feature the reference offers is implemented, except [repository non-goals](../../../CONTRIBUTING.md#repository-non-goals).
4. Its folder explains the lamp, follows the [naming rules](../../../docs/models.md#names) and owns its choices.

Never report a model done while any item is untraced, not compared or not implemented.
When a link is hard to find, keep tracing or prove the route unreachable in the reference.
Prove each item against the reference alone.  Hardware tests and captures are not part of done and never outrank the reference.
Passing tests show what we do, not that it matches.  A recorded gap is still a gap.

## Compare and act

Use [model evidence](../../../docs/evidence.md) to check the claim.
A missing or unlisted ID is refused; trace only the name-chosen route where the reference has one.
Compare reachable behaviour with the [model contracts](../../../docs/model-contracts.md) and affected callers.

Fix a confirmed fault in the lamp's folder; a shared edit follows the
[sharing rules](../../../docs/architecture.md#what-is-common-and-what-belongs-to-a-model).
Respect [approval boundaries](../../../docs/models.md#approval-boundaries) and the [review standard](../../../docs/review.md).
Update user guidance when controls change and follow the [review guidance](../../../CONTRIBUTING.md#review-and-change-design).

Describe the user impact and affected identities.  Distinguish confirmed defects from gaps in evidence.
