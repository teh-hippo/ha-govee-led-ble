---
name: govee-fix
description: >-
  Diagnose a reported Govee BLE issue for one added SKU or shared core path and independently verify its root cause.
license: MIT
---

# govee-fix

> On the `rebuild` branch this skill still describes master (`const.py` profiles). It is rewritten at rebuild lock-in (`docs/rebuild/architecture.md` §8 Gates, step 4); until then, use it against master only.

Argument: an issue, exact SKU or report.
If no issue is supplied, infer it from branch and PR metadata only when the association is unambiguous; state the inference.
Use the [shared evidence method](../govee-shared.md).
This workflow diagnoses only.  Do not implement, edit, publish or close anything.

1. Gate scope and model registration before reproducing or tracing anything.
   Check every mentioned SKU against `MODEL_PROFILES` in `custom_components/ha_govee_led_ble/const.py`.
   - **Not added:** `govee-fix` only diagnoses models already registered as `Supported` or `Experimental`.
     If every mentioned SKU is absent from `MODEL_PROFILES`, stop immediately, list each SKU as `Not added -> govee-add` and direct each to its own single-SKU model support request.
   - **One SKU at a time:** if an issue or report mentions multiple SKUs (with at least one registered) and no single registered SKU was explicitly selected, stop and return a short table of each mentioned SKU with its status (`Supported`, `Experimental` or `Not added -> govee-add`), then ask the operator which single registered SKU to diagnose first.
     Do not diagnose multiple SKUs in one pass; expand to other SKUs only after the chosen SKU's root cause proves to be shared.
   - **Shared-core exception:** a SKU-free diagnosis is allowed only for model-independent integration failures (for example config flow, discovery or Effect Studio UI bugs).
     In that case, skip model- and profile-specific steps in the shared evidence method and trace the failing public entry point directly.
2. Reproduce or characterise the symptom for the selected target through its public entry point, preserving the reported revision, options, starting state and action sequence.
   Compare last-known-working and first-failing versions when regression evidence exists.
3. Trace the active route to the earliest proven divergence and identify a cause without proposing a solution.
   State the trigger, affected revision, expected and observed result, strongest evidence and any unproven step.
4. If a root cause is established, give a fresh agent the evidence and candidate cause without the proposed solution.
   Require that agent to trace the route independently; reconcile any disagreement or mark the diagnosis blocked.
5. Explain why `govee-audit` did not detect this cause.
   Classify the miss as scope, route-class sampling, revision/evidence, state transition or audit logic.
   Suggest one narrow, testable improvement only when the current audit rules permit the miss and the improvement preserves profile-driven behaviour.
6. Return the verified diagnosis and audit-miss finding, or clearly state the missing evidence.
   Lead with the exact target SKU and its registration status (`Supported` or `Experimental`), or `Shared core` for a SKU-free diagnosis.
   Do not include a fix plan, protocol workaround or release action.
