---
name: govee-model
description: Investigate, assess, repair or add Govee BLE models against reachable reference behaviour.
license: MIT
---

# govee-model

Find which code handles the requested action for that lamp.  Check claims about a release against its published tag,
not the checkout.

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

Finish one model, or a group proved to share a page, before starting the next.
Start with the [evidence guide](../../../docs/evidence.md#start-here) and its private route index.
Save findings as you go, beside that private guide.
Write down what the reference does before reading our declaration.  Cover these in order:

1. **Page.** Find the page the reference opens for each listed protocol ID and firmware range.
   Different versions can open different pages.
   List every tab on that page, then search each one for the controls it offers.
   A control hidden on one tab can be on another, so call it missing only after searching them all.
2. **Replies.** For each reply the page reads, decode a sample with our code and compare every field.
   Include unsolicited reports and fields we drop.
3. **Commands.** Compare the bytes sent for every control, effect and upload on every tab you listed.
4. **Limits.** Compare version checks, menus and ranges.
5. **Timing.** Compare the waits between packets, the wait for a reply and the number of retries.
6. **Recovery.** List what the page reads on connect, polls and listens for, and check we do the same.
   Then follow our Effect Off, reconnect, reload and interrupted upload with those replies.

Call an item matching only after comparing what is sent or decoded on both sides.
Follow every branch of a support check: it can be true for a whole product type.
Two lamps can pass the same version check and still use different formats.  Check each listed protocol ID.

Then [list what we offer that the reference lacks](../../../docs/evidence.md#compare-operation-inventories), and the reverse,
and settle each as [done](#when-a-model-is-done) requires.
For `add`, compose [typed declarations](../../../docs/models.md#layout-of-__init__py) from these facts.
Before calling a route blocked, [look for the missing code](../../../docs/evidence.md#when-a-shared-implementation-is-missing).
Read-only work returns proposed corrections, not edits.

## When a model is done

A model is done only when all of these hold for every listed protocol ID, firmware range and hardware range:

1. Every reachable route is traced on both sides and matches.
2. Anything we offer beyond the reference meets the [agent rules](../../../AGENTS.md#models-and-shared-code) for more choices,
   and anything else is removed.
3. Every feature the reference offers is implemented, except [repository non-goals](../../../CONTRIBUTING.md#repository-non-goals).
4. Its folder explains the lamp, follows the [naming rules](../../../docs/models.md#names) and owns its choices.

Name every item that does not hold.  A recorded gap is still a gap.
When a link is hard to find, keep tracing or prove the route unreachable in the reference.
Only [reference code](../../../docs/evidence.md#reference-code-that-counts) proves an item, not tests, captures or hardware.
The only exceptions are the owner's approved [anomalies](../../../docs/anomalies.md).

## Compare and act

For a lamp without a listed ID, trace only the [name-chosen](../../../docs/architecture.md#31-identity-and-rules) route,
where the reference has one.
Check what users can reach against the [model contracts](../../../docs/model-contracts.md), and check the code that calls it.

Fix a confirmed fault where the [sharing rules](../../../docs/architecture.md#what-is-common-and-what-belongs-to-a-model) place it,
within the [approval boundaries](../../../docs/models.md#approval-boundaries).
Update user guidance when controls change, then [review](../../../docs/review.md) the work.

Say what users notice and which identities are affected.  Keep confirmed faults apart from things you could not trace.
