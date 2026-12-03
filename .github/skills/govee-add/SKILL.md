---
name: govee-add
description: >-
  Add complete Experimental support for an exact Govee BLE SKU and prepare it for owner testing.
license: MIT
---

# govee-add

> On the `rebuild` branch this skill still describes master (`const.py` profiles). It is rewritten at rebuild lock-in (`docs/rebuild/architecture.md` §8 Gates, step 4); until then, use it against master only.

Argument: a SKU and, if available, its support request.
Use the [shared evidence method](../govee-shared.md).
Invocation authorises local implementation and validation.
Obtain approval before creating or consolidating issues, pushing, publishing a PR or taking any other public action.

1. Check `MODEL_PROFILES` in `custom_components/ha_govee_led_ble/const.py` on the target base branch (`master`) first.
   If the exact SKU is already registered there for a completed addition, stop and hand off to `govee-fix` for a defect or `govee-audit` for a behaviour or capability review.
   If the profile exists only in an in-progress change or a just-merged PR awaiting exact-master validation for the same support request, resume at the first incomplete step.
   Otherwise use one exact-SKU support request for implementation and owner verification.
   Reuse or consolidate existing threads under [contributor policy](../../../CONTRIBUTING.md#requesting-support-or-suggesting-fixes); use the [request template](../../ISSUE_TEMPLATE/model-support.md) when none exists.
2. Build a revision-aware brief, classify the whole device and map every evidenced in-scope capability to its owning declaration, codec or shared operation.
   Keep conflicting routes and owner checks explicit.
3. Cover evidenced discovery prefixes in `manifest.json`, declare the Experimental profile and its `confirmation_issue`, and add the applicable effect and scene catalogues.
   Put the scene catalogue in `models/<sku>/scenes.json`; anything taken from master is reviewed critically first (names, fields, cruft); link the README row to the request.
   Register new Kaitai roots and outputs as needed and use existing suites for distinct contracts.
4. Run `govee-audit` against the result.
   Resolve coupled findings; a fresh audit that checks implementation correctness can also satisfy independent acceptance review.
5. Follow [change acceptance](../../../CONTRIBUTING.md#change-and-test-design), open a PR referencing the request and merge using the documented rebase-only policy.
   Stop after the Experimental support merges and exact-master validation succeeds.
6. Keep the request open for owner confirmation of the exact revision, controls tested, visible results and untested areas.
   Owner confirmation is handed to `govee-resolve`.
