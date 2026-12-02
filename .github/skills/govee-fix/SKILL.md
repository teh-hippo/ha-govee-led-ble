---
name: govee-fix
description: >-
  Diagnose a reported Govee BLE issue and independently verify its root cause.
license: MIT
---

# govee-fix

Argument: an issue, exact SKU or report.
If no issue is supplied, infer it from branch and PR metadata only when the association is unambiguous; state the inference.
Use the [shared evidence method](../govee-shared.md).
This workflow diagnoses only.  Do not implement, edit, publish or close anything.

1. Reproduce or characterise the symptom through its public entry point, preserving the reported revision, options, starting state and action sequence.
   Compare last-known-working and first-failing versions when regression evidence exists.
2. Trace the active route to the earliest proven divergence and identify a cause without proposing a solution.
   State the trigger, affected revision, expected and observed result, strongest evidence and any unproven step.
3. If a root cause is established, give a fresh agent the evidence and candidate cause without the proposed solution.
   Require that agent to trace the route independently; reconcile any disagreement or mark the diagnosis blocked.
4. Explain why `govee-audit` did not detect this cause.
   Classify the miss as scope, route-class sampling, revision/evidence, state transition or audit logic.
   Suggest one narrow, testable improvement only when the current audit rules permit the miss and the improvement preserves profile-driven behaviour.
5. Return the verified diagnosis and audit-miss finding, or clearly state the missing evidence.
   Do not include a fix plan, protocol workaround or release action.
