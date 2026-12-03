---
name: govee-audit
description: >-
  Audit delivered Govee BLE behaviour, missing support and special treatment against available evidence.
license: MIT
---

# govee-audit

> On the `rebuild` branch this skill still describes master (`const.py` profiles). It is rewritten at rebuild lock-in (`docs/rebuild/architecture.md` §8 Gates, step 4); until then, use it against master only.

Argument: a scope, one or more SKUs, an issue or a concern.
Use the [shared evidence method](../govee-shared.md).

1. Set the narrowest useful scope and check mentioned SKUs against `MODEL_PROFILES` in `custom_components/ha_govee_led_ble/const.py`.
   `govee-audit` audits delivered behaviour on registered SKUs; classify any unregistered SKU upfront as `missing support` and redirect it to `govee-add` rather than auditing it alongside registered models.
   Whole-device scope requires an explicit whole-device request, a new or weakly evidenced model, or uncertainty in identity, profile resolution, geometry or shared recovery that can affect multiple domains.
   Otherwise start from the reported operation and revision.
2. Resolve the effective profile (or every distinct revision partition for whole-device scope) and derive route classes from active declarations and callers.
   Trace the reported route and one representative of each distinct entry, predicate, codec, prerequisite, scope or recovery class.
   Exercise declared boundaries, omitted values, independent prerequisites, packet readback and multi-edit recovery where applicable.
   Expand only when a representative diverges, conflicts or leaves a material claim unresolved.
   Trace special treatment to a product declaration, wire format, distinct semantic or shared defect.
3. Run the smallest checks that establish the route and ownership boundary.
   Prepare only the generated outputs required by the selected checks.
   Report setup blockers once per affected environment and name the checks they prevented.
   Expand for shared callers or uncovered risks.
   Use a concise evidence trace for targeted work; use the detailed ledger from the shared method only for whole-device, multiple independent evidence-source or conflicting-evidence work.
   Keep live BLE qualification separate from software audit.
4. For fleet audits, reconcile verdicts against the same contract and route conditions before reporting.
   Report each shared cause once with its established scope; retain unresolved conflicts.
5. Start the report with exactly one result:
   - `Result: PASS` when every capability in scope was established;
   - `Result: FAIL` when the requested scenario or required route is broken;
   - `Result: MIXED` when part of the scope passes and a material issue remains;
   - `Result: BLOCKED` when required evidence or prerequisites prevent a conclusion.
   Follow with one plain-language sentence about user impact, then list material issues by operation, consequence, evidence and disposition.
   Use a table only when it improves scanning; do not use required glyphs or generic method caveats.
   State the next discriminating check only for an unresolved conflict or blocked result.

Standalone audits may generate ignored prerequisites but must not change tracked files.
In `govee-add`, resolve and recheck coupled implementation findings before acceptance.
