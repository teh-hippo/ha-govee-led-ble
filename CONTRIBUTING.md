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
- Prefer the narrowest loop while editing: a focused pytest target (`.venv/bin/python -m pytest tests/<path> -q`), frontend `typecheck`/`test:unit` or the affected generated-output target.
  The Vite fixture loop runs with `npm --prefix frontend run dev`; it does not require a Home Assistant restart or a release candidate.
- Keep the single packaged Studio JavaScript bundle compatible with Safari 15.6.
  Supply usable CSS fallbacks for newer features; current Playwright WebKit does not reproduce an older iOS engine.
- Use `make check-fast` after broader local changes.
  It is a checkpoint, not permission to push source-bearing work.
- Run `make check` once on the final source tree before the first push.
  Reuse that result for unchanged tracked content, including commit-only changes and a no-op rebase.
  Any source, test, generated-input or workflow change reopens the gate; fix failures before pushing. Before finishing a change, run `make check-lint check-static` and the whole suite, and say which checks you could not run.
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


## Code standards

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
  [architecture](docs/rebuild/architecture.md#31-identity-and-rules). No retired words.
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

- Fix a defect where it is caused, once, for every caller; trace every caller of what you change. Propose unrelated
  discoveries separately.
- Characterise surprising device behaviour against evidence before changing it, and record what was measured.
- A new model needs evidence for every protocol ID and rule the reference lists ([models](docs/models.md)).
- Every change gets an independent review against these standards and the [architecture](docs/rebuild/architecture.md)
  principles before it is pushed; fix what it finds or record why not. A review round tightens: it states its line
  changes (added and removed per commit) and aims for no net growth in code, tests or documents.
- Public text (issues, pull requests, comments) is approved before it is posted.

A review also asks, by area. Each question points at the standard that answers it:

- **Shared code:** Would a second model use this unchanged? ([Architecture §1](docs/rebuild/architecture.md#1-principles))
- **A model:** Is each rule one reference check, with the evidence recorded? ([Models](docs/models.md))
- **Tests:** Does the test fail without the change, and would it survive replacing the lamp? ([Tests](#tests))
- **Documents:** Does exactly one document own each fact, and is it still true? ([Architecture §1](docs/rebuild/architecture.md#1-principles))

When a review finds a failure the standards should have caught, fix the standard or the check that should have caught
it; do not add a line to this list.

Use only **Rebase and merge** for pull requests.
Do not require the head branch to contain current `master`; reconcile conflicts with a rebase, never a merge commit.
Keep the required PR checks before merging and let the post-merge `Validate` run certify the exact resulting `master` SHA.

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

