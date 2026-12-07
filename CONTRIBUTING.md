# Contributing

## Requesting support or suggesting fixes

Use one issue per exact SKU for support requests, bug reports, implementation and owner verification.
Open separate issues for multiple models even when symptoms appear related; omit a SKU only for model-independent integration bugs.
Use a [model support request](.github/ISSUE_TEMPLATE/model-support.md) for unregistered SKUs, keep Experimental qualification results and failures on that model's linked support request (cross-linking any separate bug report from it), and use a [bug report](.github/ISSUE_TEMPLATE/bug-report.md) for Supported models or model-independent bugs.
Include the SKU in the title and description; point `confirmation_issue` and the README Experimental link to the model's support request.
Name affected models in issue and PR descriptions.

When consolidating existing threads, retain active owner discussion; otherwise prefer the original request.
Preserve closed-thread history, link it from the survivor and update feedback links.
New Supported-model bugs and features use fresh issues, retaining historical feedback links.

Describe problems through observed behaviour and sanitised diagnostics.
Put protocol corrections in the model's `.ksy`.
Keep Bluetooth addresses, serial numbers, account details and other unique identifiers private.

## Architecture

> On the `rebuild` branch this section, down to Support status, describes master. The rebuild's design is
> [docs/rebuild/architecture.md](docs/rebuild/architecture.md); this section is rewritten at lock-in.

One shared Home Assistant light core serves explicit product declarations.
Model files own product facts, Kaitai owns wire structure, and shared runtime operations own execution.

### Shared core and product boundaries

- Kaitai schemas are the source of truth for BLE wire structure.  Generated protocol types carry wire differences into codecs; shared Python must not reconstruct or select raw structures by exact SKU.
- Exact models are expected to expose distinct product facts and wire or semantic formats.
  Keep those differences in profiles, catalogues and narrow codecs selected through declared grammars or typed semantics, never as exact-model patches in shared execution.
  Model names in declarations and codecs are not evidence of SKU-dependent shared execution.
- Common code owns behaviour that has one contract across models.
  A shared capability must mean the same thing to every caller; adjacent facts with different consequences require separate fields rather than inferred compatibility.
- Adding a new SKU should normally require only explicit product declarations, Kaitai evidence and the narrowest new codec needed to join existing shared capability paths.
  If support requires scattered exact-model branches, fix the missing shared boundary instead of treating the product as a snowflake.
- Model-specific exceptions can remain when evidence requires them.
  Trace the active declaration through preparation, transport, observation and recovery, name the preserved contract and keep the exception at its owning boundary.
- The Home Assistant integration is the public product.  Expose stable entities and controls first, then keep protocol and product details below that boundary.

### Shared behaviour and product differences

- Trace declarations, public controls, preparation, transport, observations and recovery across equivalent entry points and capability combinations.
- Follow active caller selection and precedence before comparing codecs; an available builder is not proof that a device uses it.
- Classify differences as product facts, wire formats, distinct semantics or shared defects.
  Use existing seams first; justify new ones with evidence.
- Fix shared causes at their owning layer, migrate callers and remove duplicate paths and state.
  Evidenced semantic overrides are narrow, typed and capability-selected, preserving shared boundaries and other profiles.
- Keep ordinary controls independent of optional features.
  Capabilities authorise workflows; grammars encode them.
  Preserve semantic intent through preparation.
- Effect Studio reads and direct BLE operations honour the Home Assistant primary-light entity policy.
  `read` or `control` grants Studio viewing; `control` grants that light's physical operations.
  Shared library, default and configuration mutations remain administrator-only.
- Identify entities by stable identity and declared role.
  The primary light retains its role when disabled or absent.
  Sources have independently addressable power, explicit colour modes and native attributes.
  Separate main-light modes, device-wide capabilities and wire grammars.

### Capability and protocol authority

- `models/<sku>/` holds one complete, explicit model per exact SKU: typed facts, revisions and capability mapping.
  Share Kaitai blocks and writers; each SKU schema declares its own command, status and effect frames.
  Cover every evidenced revision within scope.
- Each temperature-capable SKU declares its Kelvin ranges, including revision differences.
  Use Home Assistant's native temperature mode and bounds.
  Normalise requests and restoration to the effective range; retain valid native Kelvin observations.
  Companion colours are protocol data.
  White mode requires a qualified temperature for exact restoration.
- Shared designs retain authored content, identity and source metadata.
  Resolve target-local values separately, preserving other defaults.
  Qualify semantics independently of names and wire numbers.
- Keep authored catalogue references distinct from resolved target scene identities through selection, application, attribution and reload.
  Persist explicit scene selectors independently of catalogue display names; authored programmes can have no native name.
  The release contract, narrowed by the effective profile, governs support, apply projections, defaults and template resolution.
  Advertised defaults must compile within it.
  Qualify each authoring workflow independently; template identity survives readiness changes and reload.
  Represent unknown, unsupported and explicitly disabled separately.
- Kaitai owns BLE wire structure and protocol documentation: shared blocks in `protocol/blocks/`, each SKU's schema in `models/<sku>/<sku>.ksy`.
  A model's evidence lives on the model (`experimental`, `confirmation_issue`), never in a folder name; uncertain bytes stay opaque.
  Generate runtime outputs and preserve unknown fields as opaque data.
  Apply evidenced compatibility policy over generated shapes; required encryption takes precedence.
- A model's scene catalogue is `models/<sku>/scenes.json`. Nothing comes over from master unreviewed: when a model migrates, review its master catalogue and schema critically (names, fields, cruft) before adding them.
  Model plans and findings live in their issue or PR.

### Evidence-led model work

Use available evidence to confirm the active operation and revision; an issue, capture, starting brief or public source can provide the entry point.
Distinguish evidence strength from the conclusion, and a software comparison from hardware confirmation.
Record competing routes and the observation that would distinguish them.
Keep private references out of the repository and public discussion.
The [`govee-model` skill](.github/skills/govee-model/SKILL.md) covers model investigation and reporting.

### Identity qualification

- Evaluate revision prerequisites together.
  Dependent controls require complete, consistent live evidence.
  Missing identity is temporary readiness; retain safe bootstrap controls and final-write checks.
- For subscription-qualified identity, cached values serve presentation.
  Reconcile fresh markers, current-subscription advertisements and declared identity reads.
  Protocol authority lasts for its subscription, independently of scanner-cache expiry.
  Observed state retains its own lifetime.
- Original controllers from before protocol IDs qualify from a fresh packet-local `ihoment_<SKU>` advertisement bound to the subscription, or from the declared exact firmware and hardware replies on that subscription and any required plaintext marker.
  A merged scanner name or a missing protocol ID alone never grants write authority.
- Reconcile expiry at operation boundaries before capturing generations; capability getters are side-effect free.
  Re-query missing control identity before client reuse and qualify bootstrap profiles before effect compilation.
- Prepare optional scene identity during scene admission.
  Scene-policy changes preserve unrelated state and revalidate dependent transfers and acknowledgements against their preparation and current authority.
- Complete preparation when the requested workflow, selector and scene are qualified, without waiting for unrelated optional identity.
- Declare optional-only revision prerequisites in `effect_identity_fields`, separately from ordinary-control identity and generations.
  Late optional replies preserve independent controls, transfers and recovery; revalidate dependent uploads when identity or authority changes.

### State, ownership and execution

- Entities adapt input and presentation; coordinators own admission, qualification, attempts and recovery.
  Ordinary controls send the first request immediately, then coalesce to the newest per control.
  Power and queued attributes share a merged stream; services, Studio and background work submit directly.
- Use complete typed requests and prepared results.
  Validate semantics and the whole operation before state-changing writes; compile once and retain revalidation metadata.
  Keep editable intent separate from wire values.
  Acquire omitted mandatory values through qualified independent observations.
- Preparation reads preserve the submitting request.
  Own only required preparation work; API identity stays background-owned until validation succeeds.
  Preview cancellation preserves owned preparation and newer requests.
- Bind work and observations to device, effective profile, layout, subscription and operation generation as applicable.
  Enter and leave task-owned contexts within device ownership.
  Revalidate at physical boundaries and invalidate knowledge with its authority.
  Newer work, observations and sessions take precedence.
- Retire field expectations when a newer owned physical attempt can change the field, including native side effects.
  Verification requires complete shapes and companion values; matching readback preserves it, contradictions revoke it.
  Separate deployment history from active attribution; reconcile live identity and observations after persistence before entity notification.

### Static appearance and effect recovery

- Ordinary effects require a complete executable static baseline before leading writes.
  Validate content, acquire readable fields under ownership and reuse that operation's observations.
  Capture intent before the first attempt; publish it at the physical mode transition.
  When changing recovery or adding a model, qualify effect admission and restoration across materially distinct static starting states, including across re-observation, rather than testing controls in isolation.
  Models explicitly declaring retained static palette readback may acquire a cold baseline while a scene, DIY or music mode is active.
  Require fresh, complete independent colours and relative levels, plus current power and brightness, and use the declared palette restoration semantics.
  This recovers the retained static bank, not an animation frame or an unknown effect body.
  Never replace original or incomplete recovery history, or downgrade invalidated history to a newly read bank.
- Without recovery history, an exact already-resident native video selector may resume with power and brightness only.
  Require fresh independent current-subscription mode and complete applicable settings, including requested template defaults; conservatively exclude unqualified supplementary parameters.
  Recheck evidence and ownership at every physical boundary, never rewrite the mode or invent a restoration target.
  Actual selection changes and exits still require the original static baseline.
- Preserve complete appearance, including segment colours, native colour semantics and relative brightness, across effect changes and every exit path.
  Keep original appearance current until the first attempt, then recovery appearance or selector through dependent completion.
  Accepted selectors remain authoritative through activation, retry and rollback; uploads authorise payloads only.
  Requalify mode and layout by independent readback, retaining colour intent; unknown supplementary selectors remain inconclusive.
- Bind rollback to its starting observations, including source settings, before persisting progress.
  Retain incomplete targets across planned release separately from the original baseline.
  Clear them after complete readback verification; static mode alone proves only mode.
  Require a usable restoration target before any exit operation's lighting writes.
- Planned idle and polling releases may suspend historical recovery intent.
  Reuse after qualifying connection, control profile, geometry and mode.
  Compare static encoding independently of optional-effect encoding and retain its actual identity prerequisites.
  Current observations and prepared writes retain their own lifetimes.
  Unexpected loss, failed release and explicit invalidation discard recovery history.
- Preserve fully delivered write-only appearances and evidence quality, including before the first effect.
  Own cold recovery preparation and retain layout through leading attributes and restoration.
  Basic static controls can establish missing recovery state.
  Separate the original baseline from immediate-prior deployment-failure recovery.
- Live effects retain the original baseline and capability-specific independent-colour/layout requirements.
  Explicit cancel and close stop future work, then restore the original owned appearance after any active transaction reaches a known boundary.
  A newer state-changing foreground control or committed Apply takes ownership; supersession retains those completed changes instead of rolling them back.
  Saved-item selection, Save and Auto Save during Live use the same preview session; library persistence does not commit the physical appearance.
  Read-only refreshes and admission supersession do not transfer appearance ownership.
  Internal recovery uses its own prepared authority and original baseline.
  Confirm readable power-off independently; otherwise require completed delivery.
- Native static RGB authoring uses ordinary segment controls.
  Canvas starts and clears every segment to RGB black (Off); saved compositions define all logical segments as RGB intent.
  Omitted segments mean unchanged only in low-level transient paints.

### Geometry, colour and evidence

- Update geometry and derived counts together within declared capacity.
  Equivalent profile resolution preserves observations and transactions.
  Partitions cover each position exactly once, excluding separately addressed sources.
  Require geometry for operations addressing it; preserve siblings with qualified state and mappings that leave them unchanged.
  Qualify source-selection constraints with current-subscription flags before writes.
- Qualify shared temperature hints against complete current source colours, preserving explicit intent.
  Presentation inference and exact restoration have separate authority.
  Retain colour semantics at write granularity alongside complete RGB and brightness palettes, including mixed layouts.
  Reconstruct unknown native intent through evidenced declared operations.
  Recovery may retain complete delivered write-only colours and levels; Preview requires independent observations.
  Qualify each readable field independently of its write capability, and enforce dependent read authority at both physical query and subscription observation boundaries.
  Dependent reads require explicit protocol admission even when writes are unrestricted.
- Distinguish admission, preparation, physical attempt, completed delivery and independent confirmation.
  Track physical attempts explicitly and qualify observations independently of optimistic state and expired expectations.
  Write-only delivery completes after required acknowledgements.
  Missing independent readback for readable Studio deployments remains uncertain, without replay or rollback solely to obtain confirmation.
  The first upload attempt invalidates active workspace attribution for its overwritten selector, not unrelated selectors.
  Rollback and retransmission require failure evidence beyond missing readback.

### Resource ownership

- Scope state, locks and reservations to their resource; keep unrelated items independent during I/O.
  Derived compatibility views follow library generations and effective profiles.
- Cache derived results at their owning layer and invalidate on meaningful changes.
  Serialise changed observations and background writes while accepting newer edits.
  Background updates preserve focus and unsaved content; foreground operations own editor locking.

### Transport, recovery and lifecycle

- Route physical writes through common guarded transport.
  Use validated acknowledgements, transitions and completion-driven backpressure; timeouts bound failures.
  Track replies before writes, learn silence from successful subscription-local attempts and restore pacing on valid late replies.
- Resolve GATT characteristics within their owning service and use the resolved object for I/O.
- Submit multipart transfers, including injected writers, as complete prevalidated ordered transactions.
  Separate authored length from padding and preserve bytes except for requested edits.
  Bind chunks to their authorising sequence; retain typed metadata outside packet state.
  Invalidate payload knowledge at the first physical attempt; replace it after complete delivery and required acknowledgement.
  Subscription or profile invalidation completes pending waits.
- Shared batch execution and recovery operate independently of written values.
  Attribute partial failures under ownership, reconcile earlier attempts after rejection and recover affected state.
  Rollback preserves fresh observations, newer ownership and the original error, releasing reservations and tasks on cancellation.
- Preserve failure classification through wrappers.
  Connection retries require connection failures; missing verdicts, rejection, ownership and programming errors retain their outcomes.
  Completed uploads awaiting verdicts remain single transfers across subscription loss.
  Admit foreground retransmission independently of background availability.
- Initialise owners before lifecycle callbacks.
  Drain tasks, acknowledgements and retired clients through cancellation and teardown, including disconnected links.
  Bound cleanup to its owning client.

## Support status

New models merge as `Experimental` and ship through operator-published master candidates.
Reference the request in the PR; keep it open through implementation and owner testing.
After an owner confirms that exact model on hardware, clear `experimental` in `models/<sku>/__init__.py` and update the README.
Confirm software and owner hardware separately.

## Repository non-goals

Runtime support excludes these features for every model, including Experimental ones:

- AI filters;
- Wi-Fi provisioning, cloud control, or account and network setup;
- on-device timers, countdowns or schedules (use Home Assistant automations);
- phone or host microphone capture, or audio-derived control;
- continuous host-driven BLE streaming for real-time audio or animation;
- firmware or OTA updates;
- animated scene previews; or
- camera calibration that depends on Govee Wi-Fi or cloud services.

Decode-only Kaitai documentation remains in scope.

## Development

The Makefile owns build orchestration:

| Command | Purpose |
| --- | --- |
| `make bootstrap` | Verify required tools and install locked Python/frontend dependencies and the Playwright WebKit browser that `make check` runs. |
| `make protocol` | Generate protocol code for backend tests or scene refresh in a fresh checkout, and after `.ksy` changes. |
| `make verify-protocol` | Audit-only: independently regenerate Kaitai output under `.build`, compare the ignored local runtime mirror, then run parser checks without modifying or importing that mirror. |
| `make frontend` | Build packaged frontend assets, including those read by Python editor tests. |
| `make fixtures` | Generate frontend contract fixtures when required. |
| `make build` | Build protocol and frontend outputs. |
| `make check-fast` | Run a broad non-hardware checkpoint: lint, generated outputs, fixtures and frontend/static contracts. |
| `make check` | Completion gate, including independent generated-output verification, full Python branch coverage and mobile WebKit. |
| `make package` | Produce a requested distributable archive. |

CI requires exact-run contract fixtures, package reproducibility and a fail-closed aggregate Check for source-bearing runs.
Semantic-release commits use the lightweight path only after exact version-only diff verification and successful validation of their parent.

- Start with `make bootstrap` in each native checkout, or use the optional dev container as a wrapper around the same target.
  Native development is the default; OS prerequisites are Git, uv, `kaitai-struct-compiler` 0.11, the Node.js version in `.node-version` and the C toolchain required by native Python dependencies.
  Install Kaitai from its [official Debian package](https://kaitai.io/#download-linux-deb); `make` verifies the repository-pinned version.
  WebKit also needs its system libraries (`npm --prefix frontend exec -- playwright install-deps webkit`, as root).
  GitHub provisions Kaitai, uv and Node.js with dedicated setup steps, and WebKit through the browser job's container.
  Install `typescript-language-server` manually on `PATH` for editor support; it is not a build dependency.
- Prefer the narrowest loop while editing: a focused pytest target, frontend `typecheck`/`test:unit` or the affected generated-output target.
  The Vite fixture loop runs with `npm --prefix frontend run dev`; it does not require a Home Assistant restart or a release candidate.
- Keep the single packaged Studio JavaScript bundle compatible with Safari 15.6.
  Supply usable CSS fallbacks for newer features; current Playwright WebKit does not reproduce an older iOS engine.
- Use `make check-fast` after broader local changes.
  It is a checkpoint, not permission to push source-bearing work.
- Run `make check` once on the final source tree before the first push.
  Reuse that result for unchanged tracked content, including commit-only changes and a no-op rebase.
  Any source, test, generated-input or workflow change reopens the gate; fix failures before pushing.
- Run independent pytest processes serially within a checkout; use the runner's workers for parallel tests.
  Use `PYTEST_WORKERS=1` to diagnose collisions, then fix resource ownership.
- Use Home Assistant's published `pytest-homeassistant` package, including its `bluetooth` extra, as the test-framework authority.
  Do not install `pytest-homeassistant-custom-component` alongside it or override pytest away from its supported version.
  Upgrade Home Assistant and the test package together.
- Prefer Core-owned fixtures and helpers for `HomeAssistant`, config entries, registries, storage, WebSocket/HTTP clients, time and Bluetooth manager state.
  Keep a local fixture only for a Govee protocol, transport, recovery, storage-port or test-environment responsibility that Core does not provide.
- Use `enable_bluetooth` with the published advertisement builders and injection helpers when scanner-manager behaviour matters.
  Keep narrow unit tests direct, and retain native Bleak/ESPHome tests when they prove backend behaviour rather than Home Assistant fixture behaviour.
- Declare fixture dependencies statically, including indirect parametrised fixtures.
  Do not call `request.getfixturevalue` for async Home Assistant fixtures from inside a running async test.
- Keep mutable storage test-local.
  The gate owns its browser server, exact build, OS-assigned port and readiness check.
  Virtual event-loop clocks belong only around simulated transport.
- When an imported editor module contract changes, invalidate asset generation in both `studio/contracts.py` and `frontend/src/contracts.ts`.
- Log handled failures by operation, model and classification while preserving browser feedback.
  Use trusted reasons or exception types and source locations; keep request bodies and identifiers private.

### Code standards

Tooling enforces what it can (`make check-lint check-static`: ruff with the rule sets in `.ruff.toml`, including
`PLR2004` for magic values outside tests; strict mypy; vulture); review enforces the rest. A change that breaks one is
not finished. Silence a rule only on the line it misfires on, with the reason beside it.

- **No magic values.** A literal whose meaning is not plain where it stands (a protocol byte, size, mask, version,
  limit, count, timing or label length) is named once, by what owns it: Kaitai for anything on the wire, the model
  for device facts (`Pacing` for device timing), otherwise one constant beside its user, with a comment when the name
  cannot say it all. Derive a value from its owner instead of repeating it (`CONFIG_ENTRY_VERSION`, never `8`;
  `max(SharedValues.SelectType)`, never `3`). Stored versions are named for what they hold. `0`, `1`, halving and
  test data are exempt.
- **One source of truth.** Each fact and each rule lives in one place; a second copy of a check becomes one function.
- **Closed sets are types.** A fixed set of values is an enum or a `Literal`, not loose strings or numbers.
- **Names say what they hold**, spelled out (`firmware`, not `fw`), in the terms of the
  [architecture](docs/rebuild/architecture.md) §3.1. No retired words.
- **Typed throughout.** mypy runs strict; data is frozen dataclasses; `Any` only where schema or JSON values enter.
- **Small and direct.** One job per function. No pass-through wrappers, unused parameters, speculative options or
  dead code.
- **HA first.** Before writing a helper, look for HA's (`homeassistant.helpers`, `homeassistant.util`, the Bluetooth
  API) and use it. Event-loop code never blocks.
- **Bytes come from Kaitai.** Writers set schema fields; bit fields are schema fields too. Python never packs or masks
  message bytes. Only `protocol/transport.py` splits and joins frames, and a writer names the sizes it must give
  Kaitai before writing.
- **Errors.** Catch only what you handle, never a bare `except`. Runtime code raises plain errors; only the HA layer
  turns them into HA errors with translation keys.
- **Clear code over comments.** Names, types and small functions carry the meaning. Comment only where it is critical:
  a reason the code cannot show (a device quirk, a protocol fact, a non-obvious constraint), in plain present-tense
  English. No history ("previously", "the rebuild"), no restating the code, no docstring that repeats the name.
- **Tests** are as concise as the code and drive the core at its boundaries: the fake lamp, HA services and
  diagnostics. Never private members, never a sleep standing in for an event, never a test that only pins an
  incidental detail. Per-model tests cover only what a model owns. A shared shape no shipped model has yet is tested
  on a test-only lamp in `tests/lamps/` (its `.ksy` beside it, compiled by `make protocol`), never a made-up SKU in
  the integration. A fix extends or replaces the test that should have caught it before adding one.

### Change design

- Fix a defect where it is caused, once, for every caller; trace every caller of what you change. Propose unrelated
  discoveries separately.
- Characterise surprising device behaviour against evidence before changing it, and record what was measured.
- A new model needs evidence for every protocol ID and rule the reference lists (architecture §3.1).
- Every change gets an independent review against these standards and architecture §1 before it is pushed; fix what
  it finds or record why not.
- Public text (issues, pull requests, comments) is approved before it is posted.

Use only **Rebase and merge** for pull requests.
Do not require the head branch to contain current `master`; reconcile conflicts with a rebase, never a merge commit.
Keep the required PR checks before merging and let the post-merge `Validate` run certify the exact resulting `master` SHA.

### Dependency caches

Retain dependency pins, Home Assistant verification and required native compilation.
Share compatible dependency-only caches across validation and packaging; master uses trusted default-branch caches.
Prune with `uv cache prune --ci`.
Every source-bearing run performs clean generation, verification and exact-SHA acceptance.
Only verified release metadata may reuse its validated parent.

## Releases

Keep `master` release-quality.
Python Semantic Release owns versions, release commits, tags and notes from Conventional Commits.
`feat`, `fix`, `perf`, `build` and breaking changes drive releases; documentation and maintenance alone leave versions unchanged.
Publication is operator-controlled; contributors and successful validation do not authorise a release.
Use [release candidates](docs/release-candidates.md) to qualify a published candidate and [release publication](docs/release-publication.md) for maintainer-only publication and recovery procedures.
