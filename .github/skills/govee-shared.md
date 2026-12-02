# Govee model evidence

[CONTRIBUTING](../../CONTRIBUTING.md) owns scope, architecture and acceptance.
[Release candidates](../../docs/release-candidates.md) owns publication and qualification.

## Find the active route

Record the checkout SHA privately with the requested operation and known SKU, Pact, hardware and firmware.
Include that revision in the report only when the result is revision-specific or needs a reproducible pin.
Check for exact-SKU reports and read the confirmation thread when available, including the latest owner retest.
Separate what worked, what failed and what was missing on each reported version.
A later broad confirmation can establish that the expanded build works on that model, but does not confirm every feature or resolve a specific failure without evidence for that operation.
Use the exact-SKU brief in the maintainer-provided evidence workspace when available; the index, captures, profile and active callers are other entry points.
If private evidence is unavailable, use available public evidence and record the resulting limits.
Keep private references in private notes; describe behaviour in original wording in public material.

Trace the selected revision and operation from public control through profile, catalogue or codec to preparation, transport, observation and recovery as applicable.
Trace vendor routes from the exact product's registered user entry point to the emitted controller.
A controller or builder named for the SKU proves only that some caller uses it; confirm which feature registers that caller before adopting its wire format.
Trace required observations back to the connection, setup refresh or preceding action.
Replay stateful transitions under the reporter's effective options (including default `release` mode) and across reconnects that re-resolve profile or identity, never only in `hold` mode or preloaded connected state.
Cover materially distinct starting states within the audited contract (cold RGB, cold Kelvin, nonuniform per-segment states, and cold external effects or DIY) across planned release, reconnect, `effect: off` recovery and second-effect re-entry on segmented-source, flat-segment and write-only segmented paths.
Verify the behavioural assumption classes governing each active transition (authoritative reply field per mode, write-verification invariants, upload/activation pairing, and retained-bank vs rendered readback) across both inherited profile defaults and explicitly set profile flags.
For a temporary safety refusal, check that the guard blocks the operation without its prerequisite, allows it once the prerequisite is met, still allows re-entry after recovery and a clean planned BLE release, and that the target revision has an evidenced, reachable live source for every required runtime prerequisite (identity confirmation without assuming connected advertisements, Pact queries or a Format-2 marker without evidence, plus required read domains, segment geometry, query/reply schemas and post-connect setup refresh policy).
Check user-facing mode labels against exact-SKU evidence and inspect the built Home Assistant `effect_list` for missing modes or unintended `[Scene]`/`[Reactive]` selector collisions.
Check registry precedence, overrides, exact-SKU or product-type predicates inside shared family handlers, and fallback callers when they can select a different route or narrow whole-device, per-segment or per-source scope.
Treat the starting brief as navigation rather than proof of family parity; re-verify per-SKU branches for RGB, colour temperature, relative brightness, retained-bank readback and upload/selector pairing independently.
Keep simulated test replies faithful to hardware evidence (such as nonuniform palettes, retained banks or independent reply flags) rather than mutating mock state to satisfy the hypothesis under test, and diff test edits during change acceptance so removed assertions are caught before merge.
Use indexed routes to save navigation, and recheck their scope and freshness when the conclusion depends on them.
Use symbol navigation when available; bounded search and file reads also work.

For a whole device, classify discovery/identity, physical and logical geometry, ordinary controls, status, settings, scenes, music, DIY and other effects, and recovery.
Include applicable entry points, revision boundaries, and evidenced missing or gated capabilities.
Choose representative operations by the route they actually take, including different prerequisites or encodings behind the same control, and exercise stateful sequences across planned idle release, reconnect, recovery and cold external mode entry rather than only single-step connected calls with preloaded recovery state.
For a targeted report, follow the affected contract across coupled prerequisites, equivalent callers and sibling profiles.

## Maintain the evidence ledger

Maintain a claim ledger before evaluating or reporting any material result.
Every claim that can affect a conclusion requires a row with:

- the operation, exact SKU and complete revision tuple (Pact type and code, firmware, hardware, and any other relevant revision marker);
- the exact source and revision provenance, including capture/thread/reference location, observation or retrieval date, and the checkout or release where code evidence was checked;
- source reachability: a durable public reference, public but revision-limited reference, private maintainer evidence, or unavailable source;
- its authority class;
- the inspected Home Assistant public entry points and route result, explicitly recording absence or the blocking point; when an executable route exists, its terminal handoff at admission, a writer, acknowledgement, observation or recovery;
- the expected result and observed result in the same operation and revision context;
- the freshness check, its date and whether it passed;
- its disposition: match, software defect, missing support, evidence conflict, policy/non-goal or unchecked.

Mark unavailable revision fields explicitly; never fill them by inference from another SKU or Pact.
Do not combine claims from unlike revision tuples.

Use exactly one of these authority classes for the evidentiary source:

- **exact owner observation:** the owner reports a result for the stated SKU and complete revision;
- **capture:** independently inspectable bytes or diagnostics attributable to that revision;
- **vendor client analysis:** maintainer-provided analysis of registered vendor-client sender or parser logic for that SKU, establishing client behaviour only and never physical acceptance;
- **independent public reference:** a publicly reachable source not authored by this integration;
- **profile declaration:** a repository product claim or capability declaration;
- **KSY structural authority:** a supported Kaitai schema's field layout or codec structure;
- **speculative KSY hypothesis/comment:** an unqualified parser placement, value interpretation or comment under `speculative/`;
- **generated mirror:** generated protocol output derived from Kaitai;
- **active runtime:** the currently selected public product path, profile and codec execution.

Authority classes are not interchangeable.
An owner observation establishes a reported product result, a capture establishes only its inspectable bytes, and active runtime establishes software reachability rather than physical acceptance.
KSY structure establishes wire layout, not valid product bounds or supported operations.
Exact-SKU evidence does not establish behaviour for a shared-codec neighbour, and shared-codec inference does not establish exact-SKU physical behaviour.
Generated output is non-authoritative until the Kaitai input is fresh and the ignored local runtime mirror has passed the non-mutating `make verify-protocol-fresh` check; regeneration source authority remains with Kaitai.
Public reachability records whether another reviewer can inspect the source, not whether a software operation is reachable.

For public reachability, inspect the offered Home Assistant entities, services, Studio actions and other applicable public entry points.
Record absent routes and routes blocked before execution without assuming that the operation is supported; do not invent a terminal handoff where no route exists.
When a route exists, trace it through admission and name its last proven terminal handoff.
Public availability of a control or successful handoff to a writer does not prove acknowledgement, physical acceptance or independent readback.

## Establish device-side capability

Identify where the operation runs and what BLE actually carries.
A vendor-app feature or a cloud or LAN control does not by itself establish an equivalent device-side BLE operation.
For example, distinguish onboard music modes from phone or host audio processing, which is a [repository non-goal](../../CONTRIBUTING.md#repository-non-goals) even if the results are sent over BLE.
If the execution path is unknown, leave the capability unchecked.
When a device answers other commands on the same link but withholds one verdict, suspect that request's route and encoding before transport, timing or firmware.
Do not progress past a missing verdict without evidence that the exact route has none.

For geometry, compare addressable regions and coverage on the same transport and revision.
A different transport's count alone does not establish missing BLE groups, even if the values carry the same label.

## Establish and report the result

- **Basis:** exact capture or owner observation, active exact route, demonstrated shared route, public reference or inference.
  A catalogue entry, profile flag or passing codec test does not establish what Home Assistant offers or executes.
  Public specifications do not prove wire behaviour.
  A permanent capability exclusion needs independent product evidence or [project policy](../../CONTRIBUTING.md#repository-non-goals) to justify it.
  A declared profile fact, its owner confirmation and a runtime observation are separate authorities; do not merge one into another.
  A diagnostic or cached value does not invalidate an independently declared and owner-confirmed product fact.
- **Disposition:** confirmed match, defect, gap, conflict, policy/non-goal or unchecked.
  A defect needs an established contract and a demonstrated divergence in the same context.
  The divergence needs a trigger from a public route or an evidenced device emission; internal disagreement alone is unchecked.
  Fields an exact profile leaves unset fall back to `ModelProfile` defaults, which are not product declarations.
  When a material conclusion for a transition or recovery path depends on uncaptured device readback matching such a default rather than a proven public-route defect, record that conclusion and its missing observation as unchecked instead of confirmed or defective, without downgrading owner-confirmed Supported models.
  Missing support requires evidence of an in-scope device-side operation on the exact SKU and no usable integration route.
  A missing feature-level owner retest is not itself a finding and does not invalidate a model's Supported status.
  An offered control that rejects valid requests even when its prerequisites are met can be a software defect; that does not establish that the hardware supports the requested operation.
  Software proof can establish a software defect; it does not qualify physical behaviour.
  A standalone audit does not require live execution; physical qualification belongs to the [release-candidate runbook](../../docs/release-candidates.md).
  An internal evidence marker or speculative parser location records uncertainty at that boundary; it is not itself a user-visible finding.
  Record credible alternatives and the revision, caller or observation that would distinguish them.
- **Impact:** rank reachable user consequences separately from evidence strength.
  Missing evidence or prerequisites are unchecked, not unsupported.

For each material result, give the operation, active evidence and observed result.
Name the affected user operation and its consequence before describing protocol bytes, ACKs or codec labels.
Before assigning severity, cross-check the final report against the ledger:
each finding must identify its row, use the same SKU and revision provenance, and record the inspected public entry points and route result; require a terminal handoff only when a route exists.
Keep authority, expected result and disposition distinct.
Remove unledgered claims, downgrade unreconciled revision or route claims to unchecked, and resolve any stale generated mirror before using it.
Omit generic audit-method caveats when they do not affect a material result.
Never report unperformed live BLE operation or physical qualification as an audit finding, gap, severity or limitation.
Do not downgrade or require requalification of owner-confirmed Supported models solely because of internal evidence annotations or synthetic-test limitations.
Compare generated bytes with independent expected bytes before claiming a wire match.
Record exact-model discoveries in the evidence workspace when updates are in scope; suggest them in a read-only report otherwise.
