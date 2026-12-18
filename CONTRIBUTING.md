# Contributing

## Requesting support or suggesting fixes

Keep one support request per exact SKU for initial support and owner verification, not one issue for its lifetime.
Work on a model starts from its SKU and the reference, not from an issue thread.
Open separate issues for multiple models even when symptoms appear related; omit a SKU only for model-independent integration bugs.
Use a [model support request](.github/ISSUE_TEMPLATE/model-support.yml) for unregistered SKUs and a [bug report](.github/ISSUE_TEMPLATE/bug-report.yml) for any implemented model or shared fault.
Keep Experimental confirmations on the linked request.  Maintainers split distinct bugs out of confirmations and cross-link them rather than asking owners to file twice.
Include the SKU in the title and description; point `confirmation_issue` and the README Experimental link to the model's support request.
Name affected models in issue and PR descriptions.

When consolidating existing threads, retain active owner discussion; otherwise prefer the original request.
Preserve closed-thread history, link it from the survivor and update feedback links.
New Supported-model bugs and features use fresh issues, retaining historical feedback links.

Describe problems through observed behaviour and sanitised diagnostics.
Correct message layouts in the model's `.ksy` or the shared block that defines them.
Keep Bluetooth addresses, serial numbers, account details and other unique identifiers private.

## Support status

Retain the existing model's status and any active confirmation issue when changing its implementation.
Check for owner-confirmed promotions on `master` since the stable release before carrying an older status forward.
Both labels require the same engineering work.  Missing in-scope behaviour is a defect, not a consequence of the label.
Owner confirmation does not prove every feature or firmware was tested.  Document [known limits](docs/known-problems.md).
The 9.0 baseline grandfathered existing models as Supported without claiming hardware verification.
New models start as `Experimental` and ship through operator-published master candidates.
Check the [historical baseline gate](docs/compatibility.md#the-byte-baseline) before admission.
Link the model's issue from the PR; it stays open until an owner confirms the model.
Owner confirmation is required for promotion from `Experimental` to `Supported`, not for implementation.
A credible report that the exact model works in ordinary use is enough, even without a feature checklist.
Discovery or connection alone is not confirmation.
Track specific defects separately if ordinary use is confirmed.  If the report is ambiguous, ask what worked.
After confirmation, clear `experimental` in `models/<sku>/__init__.py` and update the README.
An unfamiliar protocol ID on a known model is a separate revision report, not a change to the whole model's status.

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
| `make frontend` | Build packaged frontend assets, including those read by Python editor tests. |
| `make build` | Build protocol and frontend outputs. |
| `make check-fast` | Run a broad non-hardware checkpoint: lint, generated outputs and frontend/static contracts. |
| `make check-local` | Opt in to Bash syntax and type-aware frontend lint.  npm fetches pinned Oxlint tools on first use. |
| `make check-core` | Run `make check-fast` and the full Python suite without WebKit. |
| `make check` | Completion gate: `make check-core` plus mobile WebKit. |
| `make package` | Produce a requested distributable archive. |

CI requires package reproducibility and a fail-closed aggregate Check for source-bearing runs.
Semantic-release commits use the lightweight path only after exact version-only diff verification and successful validation of their parent.

- Start with `make bootstrap` in each native checkout, or use the optional dev container as a wrapper around the same target.
  Native development is the default; OS prerequisites are Git, uv, `kaitai-struct-compiler` 0.11, the Node.js version in `.node-version` and the C toolchain required by native Python dependencies.
  Install Kaitai from its [official Debian package](https://kaitai.io/#download-linux-deb); `make` verifies the repository-pinned version.
  WebKit also needs its system libraries (`npm --prefix frontend exec -- playwright install-deps webkit`, as root).
  GitHub provisions Kaitai, uv and Node.js with dedicated setup steps, and WebKit through the browser job's container.
- Test small changed behaviours and affected existing behaviour while editing, using the narrowest checks: a focused
  pytest run (`uv run --no-sync pytest tests -k <expression> -q`), frontend `typecheck` or `test:unit`, or the affected build target.
  The Vite fixture loop runs with `npm --prefix frontend run dev`; it does not require a Home Assistant restart or a release candidate.
  For a device-free drawing review, open `/tests/browser/fixtures/drawing-editor.html` on the printed local URL.
  Stop the dev server before `make check` so WebKit can start its own.  Use the real editor and shared Studio controls.
  Try both a narrow editor and a wide one, including a wide viewport with limited editor space.
  Start a blank draft, add a second layer, draw distinct strokes, switch layers, clear and undo.
  Check the actual pixels: a valid catalogue example can contain sample paint that must not enter a new draft.
  A browser preview verifies editing, not lamp playback.
- Keep the single packaged Studio JavaScript bundle compatible with Safari 15.6.
  Supply usable CSS fallbacks for newer features; current Playwright WebKit does not reproduce an older iOS engine.
- Focus tests while iterating, use `make check-fast` for broader changes and run `make check` on the final integrated
  code before finishing or pushing.  Report skipped checks.  Repeat passed checks, including hardware trials, only
  when changes or new evidence could invalidate them.  Hardware still requires [approval](AGENTS.md#devices).
- Run independent pytest processes serially within a checkout; use the runner's workers for parallel tests.
  Use `PYTEST_WORKERS=1` to diagnose collisions, then fix resource ownership.
- `make check-tests` requires [more than 95% coverage per integration module](https://contributors.home-assistant.io/core/quality-scale/test-coverage/)
  and full config flow coverage, including branches.  Use `uv run --no-sync coverage report -m` for missing paths.
  Exercise user actions and failure recovery rather than testing implementation details.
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
- Studio reads the integration version from `manifest.json` and loads the content-hashed bundle URL the backend emits.
- Log handled failures by operation, model and classification while preserving browser feedback.
  Use trusted reasons or exception types and source locations; keep request bodies and identifiers private.


## Code standards

Tooling enforces what it can (`make check-lint check-static`: ruff with the rule sets in `.ruff.toml`, including
`PLR2004` for magic values outside tests; strict mypy; vulture); review enforces the rest. A change that breaks one is
not finished. Silence a rule only on the line it misfires on, with the reason beside it.

`make check-lint` checks direct private access in the integration's top-level modules, effects, runtime, encryption, scripts and Python tests (`SLF001`).
`make check-local` checks floating promises and switch exhaustiveness across frontend sources, tests and tooling, and unsafe `any` use in shipped sources.
The layer tests also check private integration imports and literal reflective access in tests.
Review computed names, aliases and overrides separately against documented APIs.

- **No magic values.** A literal whose meaning is not plain where it stands (a protocol byte, size, mask, version,
  limit, count, timing or label length) is named once, by what owns it: Kaitai for anything on the wire, the model
  for device facts (`Pacing` for device timing), otherwise one constant beside its user, with a comment when the name
  cannot say it all. Derive a value from its owner instead of repeating it (`CONFIG_ENTRY_VERSION`, never `8`;
  `max(SharedValues.SelectType)`, never `3`). Stored versions are named for what they hold. `0`, `1`, halving and
  test data are exempt.
- **One source of truth.** Each fact and rule lives in one place; a second copy of a check becomes one function.
  Keep documentation and agent guidance short, accurate and current.
- **Closed sets are types.** A fixed set of values is an enum or a `Literal`, not loose strings or numbers.
- **Names say what they hold**, spelled out (`firmware`, not `fw`), in the terms of the
  [architecture](docs/architecture.md#31-identity-and-rules). Name operations by purpose and distinguish wire
  formats by what differs (such as upload index width), not just a packet number. No retired words.
- **Typed throughout.** mypy runs strict; data is frozen dataclasses; `Any` only where schema or JSON values enter.
- **Small and direct.** One job per function. No pass-through wrappers, unused parameters, speculative options or
  dead code.
- **HA first.** Before writing a helper, look for HA's (`homeassistant.helpers`, `homeassistant.util`, the Bluetooth
  API) and use it. Event-loop code never blocks.
- **Bytes come from Kaitai.** Writers set schema fields; bit fields are schema fields too. Python never packs or masks
  message bytes. Only `protocol/frame.py` and `protocol/transport.py` touch whole frames (checksum, schema guard,
  splitting and joining), and a writer names the sizes it must give Kaitai before writing.
- **Errors.** Catch only what you handle, never a bare `except`. Runtime code raises plain errors; only the HA layer
  turns them into HA errors with translation keys.
- **Clear code over comments.** Names, types and small functions carry the meaning. Comment only where it is critical:
  a reason the code cannot show (a device quirk, a protocol fact, a non-obvious constraint), in plain present-tense
  English. No history ("previously", "the rebuild"), no restating the code, no docstring that repeats the name.

## Tests

The suite tests the foundations, never one model. The rules:

- **Name a test for the feature it covers**, never for a SKU. A SKU appears only in `tests/models/`, which holds the
  checker and the byte records for each model.
- **A test states the capabilities it needs and gets a lamp that has them.** There is no default lamp. Choosing a
  lamp by naming a SKU, or by binding a concrete `Model` through a fixture, is selecting by SKU.
- **A shape no shipped model has** is tested on a test-only lamp in `tests/lamps/` (its `.ksy` beside it, compiled by
  `make protocol`), never a made-up SKU in the integration.
- **One thin smoke test** runs every registered model through setup and a basic control. Everything a model owns is
  checked once, by the checker (`tests/models/check.py`), not by a test per model.
- **Drive the core at its boundaries:** the fake lamp, HA services and diagnostics. Never private members, never a
  sleep standing in for an event (synchronise on an event or a virtual clock), never a test that only pins an
  incidental detail.
- **A fix extends or replaces the test that should have caught it** before adding one. Not tested: Kaitai output
  itself, HA internals, one test per device, one test per bug report.
- Tests are as concise as the code.
- Put preset roster, identity gates and model-specific byte witnesses in `tests/models/`, extending the checker
  and its records first.  Keep `tests/effects/` cases synthetic: test compiler, validation and replay behaviour,
  not a production menu.  Enumerate consumers by their declared recipe for catalogue-wide checks.
- Exercise offline library create/update at the Studio WebSocket boundary in `tests/contract/test_studio.py`.
  Use `frontend/tests/` for behaviour the client owns, not to repeat compiler or storage checks.

| Folder | What it covers |
| --- | --- |
| `tests/protocol/` | Frames, writers, converters and uploads |
| `tests/runtime/` | Connection, identity, state and command execution against the fake lamp |
| `tests/effects/` | Effect compilation and saved scenes |
| `tests/e2e/` | A fake lamp driven through HA services to entity state |
| `tests/contract/` | Config entry, registry and Studio storage behaviour, and the Studio WebSocket API |
| `tests/models/` | The checker every model passes, its byte records and the all-models smoke test |
| `tests/lamps/` | Test-only lamps (`.ksy` sources) for shapes no model has yet |

`tests/test_layers.py` checks imports between layers.

## Review and change design

- Trace every caller and fix the cause once.  Prefer platform facilities, shared code and model data.
  Remove obsolete paths and redundant tests without losing distinct guarantees.  Report unrelated findings separately.
- Characterise surprising device behaviour against evidence before changing it, and record what was measured.
- Review a new model against the [implementation scope](docs/models.md#approval-boundaries) and
  [evidence requirements](docs/evidence.md).
- Independently review every change against these standards and the [architecture](docs/architecture.md) before push.
  Review related changes together; revisit only affected conclusions.  Fix findings or record why not.
  Report lines added and removed per commit.

A review also asks, by area. Each question points at the standard that answers it:

- **Shared code:** What existing operation or recipe did you reuse? Which consumers should change together
  if it changes, and why? ([Architecture §1](docs/architecture.md#1-principles))
- **A model:** Is each rule one reference check, with the evidence recorded? ([Evidence](docs/evidence.md))
- **Tests:** Does the test fail without the change, and would it survive replacing the lamp? ([Tests](#tests))
- **Documents:** Does exactly one document own each fact, and is it still true? ([Code standards](#code-standards))

When a review finds a failure the standards should have caught, fix the standard or the check that should have caught
it; do not add a line to this list.

## From a local change to a release candidate

For change requests, default to **Local review** unless the operator sets a different limit.
Respect read-only requests and trials.  A request to merge includes **Validated master**, not publication.
Each stage has its own gate; passing one does not authorise the next.
Agents also follow the [approval rules](AGENTS.md#continue-through-the-approved-scope).

1. **Local review.** State the user-visible change, affected callers and upgrade impact.
   Finish the in-scope investigation and implementation.  For models, resolve gaps in the required
   [reference evidence](docs/evidence.md) independently of [owner confirmation](#support-status).
   Local review is complete when the integrated change has passed [review](#review-and-change-design)
   and applicable [checks](#development) and is committed locally.
   Report the commit, results and remaining risks together.  Separate software evidence from hardware results.
   For each open issue, say what it blocks and why.  Do not treat an unexplained failure as a pass.
2. **Pull request.** Open a PR that names affected models and links their issues.  Finish with an open PR whose current
   head passes the required checks and has no blocking findings.  Merge only when requested, using
   **Rebase and merge**.  The branch need not contain current `master`;
   resolve conflicts by rebasing, never with a merge commit.
3. **Validated master.** After merging, verify that `Validate` passed for the exact current `master` SHA.
   On a same-repository merge, `Validate` can reuse a successful PR run when its tested merge tree exactly
   matches `master`.  Missing evidence or a different tree runs full checks.  Dispatch manually to force them.
   The release gate still requires the exact `master` run.  Stop here unless the operator
   explicitly requests publication.
4. **Master RC.** Follow [govee-rc](.github/skills/govee-rc/SKILL.md) for dispatch approval.
   Finish by verifying the published package.  [Qualify the published tag](docs/release-candidates.md) separately on authorised devices.
   A local hardware run does not establish which package was installed.

## Dependency caches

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
