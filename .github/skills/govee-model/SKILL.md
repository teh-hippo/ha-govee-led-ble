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
Search closed issues and released behaviour too when online, and record the example that would disprove the proposed route.
Write down what the reference does before reading our declaration.  Cover these in order:

1. **Page.** Find the product type and the page it opens for every protocol ID and firmware range.
   Settings are chosen by product type first, then SKU.  Different versions can open different pages.
2. **Replies.** For each reply the page reads, decode a sample with our code and compare every field.
   Include unsolicited reports and fields we drop.
3. **Commands.** Compare the bytes sent for every control, effect and upload the page offers.
4. **Limits.** Compare version checks, menus and ranges.
5. **Recovery.** List what the page reads on connect, polls and listens for, and check we do the same.
   Then follow our Effect Off, reconnect, reload and interrupted upload with those replies.

Call an item matching only after comparing what is sent or decoded on both sides.
Expand every branch of a support check: it can be true for a whole product type.
The same version check can still select the wrong format.  Check each protocol ID, not just the newest.
An existing test shows what we do, not that it is right.

Then list what our [operation inventory](../../../docs/evidence.md#compare-operation-inventories) has that the reference
lacks, and the reverse.  What we offer and the reference lacks is a defect: remove it.
An untraced route is unfinished.  Never accept it; ask another agent or use further study until both sides are shown.
For `add`, compose [typed declarations](../../../docs/models.md#layout-of-__init__py) from these facts.
Before calling a route blocked, [retry missing shared implementations](../../../docs/evidence.md#when-a-shared-implementation-is-missing).
Reuse a conclusion only after proving the same page, parameters and reply reader.
Finish all five steps before starting another model, and name anything you did not reach.
Read-only work returns proposed corrections, not edits.

## Compare and act

Use [model evidence](../../../docs/evidence.md) to check the claim.
If the protocol ID is unknown, trace the routes the model can actually select.
Compare reachable behaviour with the [model contracts](../../../docs/model-contracts.md) and affected callers.

For a confirmed fault, check the other IDs, firmware ranges and models that make the same choice.
Fix it in the lamp's folder.  If that seems to need a shared edit, say why the lamp cannot supply the difference and
name every lamp affected; the [sharing rules](../../../docs/architecture.md#what-is-common-and-what-belongs-to-a-model) decide.
A shared menu, version gate, scale or timing that lamps borrow is a lamp choice in the wrong place.  When it is wrong
for one lamp, copy it into each borrowing lamp's folder and correct only the lamps the evidence covers.
Report shared code that branches on a kind or option to work out lamp behaviour, even where today's result is right.
Respect [approval boundaries](../../../docs/models.md#approval-boundaries).
Every new or renamed shared shape passes a [gate review](../../../docs/review.md) first, and each model ends with a
model review.  The lamp's folder must read on its own: [names](../../../docs/models.md#names) say what happens.
Update user guidance when controls change and follow the [review guidance](../../../CONTRIBUTING.md#review-and-change-design).

Describe the user impact and affected identities.  Distinguish confirmed defects from gaps in evidence.
