# Govee evidence method

> On the `rebuild` branch this method still describes master (profiles, revision partitions). It is rewritten at rebuild
> lock-in; until then, use it against master only.

[CONTRIBUTING](../../CONTRIBUTING.md) owns architecture, acceptance and contributor-facing policy.
The Govee skills own their named workflows; [release candidates](../../docs/release-candidates.md) begins with qualification of an already-published tag.

## Select and trace evidence

Use repository evidence and evidence explicitly supplied or identified with the task.
Never assume an undisclosed index, workspace, brief or private evidence collection exists.

Keep evidence origin separate from authority.
Origin is `repository`, `observed-device` or `operator-supplied`.
Record the source, exact SKU and known revision, operation, observation or retrieval date, and checkout or release examined.
Keep private locations, source identities, proprietary methods, raw excerpts and unique device or account identifiers out of the repository and public reports.
Public material may state a non-sensitive claim and origin class without making private evidence appear publicly inspectable.

Use only the authority established by the source:

- an exact owner observation establishes a reported product result;
- a capture establishes its inspectable bytes or diagnostics;
- operator-supplied analysis establishes only the behaviour it directly demonstrates;
- an independent public reference establishes its public claim;
- a repository declaration establishes an integration product claim;
- KSY structural authority establishes wire layout, not valid product values;
- active runtime establishes software reachability, not physical acceptance.

Do not interchange authorities.
Generated protocol output remains derivative of fresh Kaitai input, and speculation is not authority.
Wire structure, software reachability, acknowledgement, physical acceptance and readback are distinct claims.

For model-specific work, resolve the effective profile for the target revision, or every distinct revision partition in whole-device work (unresolved bootstrap, original controller, and each Pact, hardware, firmware or configured-identity branch that changes capabilities, grammar, acknowledgement or readback).
For model-independent shared-core issues (for example config flow, discovery or Effect Studio UI failures), trace the failing public entry point directly instead of resolving a model profile.
Derive the relevant route plan from active declarations and callers, and judge each partition against its declared identity-qualification tier rather than assuming stricter tiers apply everywhere.
For a whole-device audit, enumerate offered or gated capabilities; otherwise trace the reported case and one representative of each materially distinct route class.
Route classes differ when their public entry, profile predicates, grammar or codec, prerequisite, scope or recovery semantics differ.
Keep exact identifiers and values in evidence rows, not in this method.

Follow a route from its public control through selection, preparation, transport, observation and recovery.
For each evidenced operation on the effective revision, exercise a declared boundary and an omitted value through each applicable stage.
Judge the route against the applicable contract and policy.
Report a defect when evidence shows a contract violation; a source trace can prove a software defect without device execution.
Use history to clarify intent, not to excuse a violation.
For each offered control, identify its own prerequisite and the fresh observation that satisfies it; a profile default, optimistic state, unrelated register or earlier subscription is not proof for a retained wire field.
For every route that awaits an acknowledgement or readback on a partition, verify that a matching reply parses and satisfies the barrier under that partition's active reply grammar.
Exercise separately enabled controls independently, test matching and contradictory packet-derived readback, and follow sequential edits to confirm the first captured recovery baseline survives until exit.
If a route is absent or blocked, record that point and do not invent a terminal handoff.
Name the last proven handoff for an executable route.
Expand to affected route classes on divergence or uncertainty.
Expand to a whole-device audit when new or weakly evidenced identity, profile resolution, geometry or shared recovery can invalidate multiple domains.

## Preserve proof limits

A profile flag, catalogue entry or successful writer handoff does not prove hardware support or independent readback.
Do not infer exact-SKU behaviour from a shared-codec neighbour, or physical behaviour from a software route.
A vendor, cloud or LAN capability does not establish an equivalent BLE operation.
Compare geometry on the same transport and revision.
Speculation alone does not contradict owner-confirmed support.
Trace reachable consumers before rating impact; distinguish operational effects from diagnostic discrepancies.

For a targeted audit, retain a concise trace of operation, source, route result, expected and observed result, last proven step and disposition.
Use a detailed evidence ledger only for whole-device, multiple independent evidence-source or conflicting-evidence work.
Mark a specific unsupported proposition `unchecked`; missing evidence is not evidence of no support.
Request another observation only when it can distinguish the material claim.

Use these dispositions consistently: `match`, `defect`, `missing support`, `evidence conflict`, `policy/non-goal` or `unchecked`.
An audit may establish a software defect without live BLE execution; physical qualification belongs to [release candidates](../../docs/release-candidates.md).
