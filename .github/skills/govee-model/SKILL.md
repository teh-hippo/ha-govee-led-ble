---
name: govee-model
description: Add, repair, affirm or assess Govee BLE models against reachable reference behaviour.
license: MIT
---

# govee-model

Follow [AGENTS.md](../../../AGENTS.md) throughout the requested scope.
Use firmware, hardware and protocol IDs when known.  Compare the checkout; verify release claims separately against the published tag.

- `add <SKU>`: cover the whole model.  Check the [byte baseline](../../../docs/compatibility.md#the-byte-baseline)
  before editing and follow [support policy](../../../CONTRIBUTING.md#support-status).
- `repair <SKU>`: trace the reported operation, prerequisites and affected callers to the first discrepancy.
- `affirm <SKU>`: assess the whole model read-only, including review.  Report rather than fix.
- `assess <scope>`: compare existing models by distinct behaviour across the requested identities.
  Fix confirmed defects and consolidate equivalent implementations.

## Compare and act

1. [Scope the comparison](../../../docs/evidence.md#scope-a-comparison) from device-list registration.
   Follow [the evidence guide](../../../docs/evidence.md#evidence-for-each-part) for each applicable capability.
   Tabulate reachable Settings & Diagnostics against `vocab.Control`: writes, read domains/selectors, BLE or Wi-Fi and allowed values.
2. Compare the declaration, schema and callers.  Match each reference check to one rule.
   Check [mode transitions](../../../docs/evidence.md#mode-transitions) before and after changes.
   Trace [effect capabilities](../../../docs/evidence.md#effect-capabilities) and [preset ownership](../../../docs/evidence.md#tracing-preset-ownership).
3. For fixes, stay within [model approval boundaries](../../../docs/models.md#a-models-files) and reproduce defects with a failing test.
   Prefer model data and schema; remove unrouted domains alongside rule fixes.
   Treat [checker failures](../../../docs/models.md#done) as evidence alarms.
4. Require [independent protocol review](../../../docs/evidence.md#independent-review).
   One reader may also cover [change review](../../../CONTRIBUTING.md#review-and-change-design).
   For changes, run [integrated checks](../../../CONTRIBUTING.md#development) and commit locally using conventional commits.

## Report at handoff

State user impact and separate correctness from coverage.
Use `FAIL` for a confirmed outstanding defect, `PASS` for verified matches within the assessed scope, otherwise `UNDETERMINED`.
Mark coverage `complete`, `partial` or `unchecked`.  A partial pass is not sign-off.
Report affected identities, shared changes, gaps and what each blocker prevents.
Classify findings as match, defect, missing support, evidence conflict, deliberate deviation or non-goal.
Document deviations in a labelled rule and [known problems](../../../docs/known-problems.md).
