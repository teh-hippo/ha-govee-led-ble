---
name: govee-audit
description: >-
  Audit delivered Govee BLE behaviour, missing support and special treatment against device evidence.
license: MIT
---

# govee-audit

Argument: one or more SKUs, an issue or a concern.
Use the [shared evidence method](../govee-shared.md).

1. Set the scope: whole device across evidenced revisions, or the requested operation and its coupled contracts.
   For a targeted audit, start from the reported symptom, choices and revision, then expand to every coupled prerequisite, sibling caller and stateful transition on that path.
   For a whole-device audit, cover every applicable domain in Step 2; severity filters findings, not which domains are inspected.
   Treat owner confirmation as a baseline for working behaviour; reconcile later reports against the audited version.
   Open a claim ledger using the mandatory fields and authority classes in the [shared evidence method](../govee-shared.md#maintain-the-evidence-ledger).
   Record unknown revision fields explicitly and keep unlike revision tuples separate.
2. Audit the delivered path against evidence and [shared boundaries](../../../CONTRIBUTING.md#shared-core-and-product-boundaries) across five axes using the [tracing procedure](../govee-shared.md#find-the-active-route):
   - **Public surface and selectors:** verify offered entities, services, Studio routes, exact-SKU mode labels and the built `effect_list` under both fresh defaults and saved options, catching missing modes or unintended `[Scene]`/`[Reactive]` collisions.
   - **Identity, connection and setup convergence:** trace cold, uncached startup under default `release` mode and across reconnects that re-resolve profile or identity.
     Verify that every live identity, encryption or geometry gate has an evidenced live source on that revision and that post-connect resolution re-evaluates setup refresh policy.
   - **Scope, wire parity and runtime prerequisites:** verify exact-SKU branches inside shared handlers, whole-device vs per-segment vs per-source scope, KSY layout vs valid product bounds, and generated-mirror freshness (`make verify-protocol-fresh`).
     Confirm every runtime prerequisite an offered control relies on (read domains, segment geometry, query/reply schemas, upload/activation pairing and write-verification invariants) is reachable; an unsatisfiable prerequisite on an offered control is a software defect.
   - **Stateful lifecycle and recovery loops:** trace materially distinct starting states (cold RGB, cold Kelvin, nonuniform per-segment paint, and cold external effect or DIY) across admission, delivery, readback, planned `release` disconnect, reconnect, `effect: off` recovery and second-effect re-entry on both segmented-source and flat-segment paths.
   - **Shared boundaries and profile assumptions:** distinguish justified product facts and narrow grammar codecs from SKU-dependent leakage in shared execution.
     Verify the underlying assumption classes (authoritative reply field per mode, write-verification invariants, upload/activation pairing, and retained-bank vs rendered readback) for both inherited defaults and explicitly set profile flags; leave unverified transitions unchecked rather than passing them.
     Before confirming a defect, follow the active guard or owner and check whether the failure exposes a shared contradiction across sibling profiles.
   In each ledger row, record the inspected public entry points, any route absence or blocking point, and, only when a route exists, its terminal proven handoff.
   Distinguish software reachability from acknowledgement, physical acceptance and readback.
   Apply the [capability evidence checks](../govee-shared.md#establish-device-side-capability) before claiming missing support or a geometry conflict.
   Leave behaviour unchecked when that path cannot be established.
3. Check available prerequisites before running the smallest tests that exercise the contract and revision boundaries.
   Expand for shared callers or uncovered risks; a test need not name the SKU to be relevant.
   Keep simulated device replies faithful to hardware evidence rather than baking in the hypothesis under test, and diff test edits during change acceptance to catch accidentally removed assertions.
   In a read-only audit, use non-mutating checks with available outputs; a missing build prerequisite limits the check, not the device.
   Live BLE operation is qualification work owned by the [release-candidate runbook](../../../docs/release-candidates.md), not an audit prerequisite or coverage gap.
   Reserve `make check` for change acceptance.
4. Report only material user-visible defects, missing supported behaviour or evidence conflicts, grouped by owning cause and impact.
   Perform a final ledger-to-report cross-check before assigning severity.
   Every finding must trace to a ledger row with matching operation, SKU, complete revision provenance, inspected public entry points and route result, authority class, freshness result and disposition.
   Require a terminal handoff only when a route exists.
   Remove unledgered claims and mark unreconciled revision, route or generated-output claims unchecked rather than inferring a finding.
   Before reporting a finding, test the strongest alternative explanation against the latest relevant owner result and active route or guard.
   Treat delegated results as candidates: trace or reproduce each before ledgering it, and leave it unchecked when its trigger is unproven.
   Lead with a positive pass when the requested scope is established and there are no findings.
   If a material software path remains unchecked, name it and the missing evidence rather than passing the whole scope.
   If there are findings, present them in a Markdown table with coloured severity glyphs: `🔴 High`, `🟠 Medium` and `🟡 Low`.
   Mention justified product differences only when needed to explain a finding.
   State the user-visible consequence in plain language before protocol terminology.
   Keep evidence annotations, synthetic coverage and runtime guardrails outside the findings list unless they conflict with the delivered or owner-confirmed behaviour.
   Distinguish a software defect, missing support and an evidence conflict.
   Propose a next discriminating check only for an actual conflict.
   Omit generic method and coverage caveats when they do not affect a finding.
   Never report unperformed live BLE operation or physical qualification as an audit finding, gap, severity or limitation.
   Do not report the checkout SHA unless it is needed to identify a reproducible or release-specific result.

Standalone audits report findings without editing files or evidence notes.
In `govee-add`, close and recheck coupled findings before acceptance.
