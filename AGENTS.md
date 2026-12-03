# Agent instructions for `ha-govee-led-ble`

## Canonical contributor guidance

Read [`CONTRIBUTING.md`](CONTRIBUTING.md) in full at the start of every task, before planning, investigating or implementing changes.
It owns architecture, test design, acceptance and contributor-facing policy, and takes precedence over this file where they differ.
Use the named Govee skills for their operational workflows; they do not authorise publication by default.
Record contributor-wide lessons there and agent-only lessons here.

## Build, lint, and test commands

Use the [Makefile targets in CONTRIBUTING](CONTRIBUTING.md#development) for setup and validation.
Source-only investigations do not require generated outputs.
Prepare the outputs required by any executable checks; state any checks that need unavailable prerequisites.

## Backend (`custom_components/**/*.py`, `tests/**/*.py`)

Use the [shared architecture](CONTRIBUTING.md#architecture) and [test guidance](CONTRIBUTING.md#development).
Trace affected callers and preserve ownership, completion and recovery boundaries.
Use the narrowest existing pytest target while iterating; use the configured workers instead of parallel pytest processes in one checkout.

## Frontend (`frontend/**`)

Use `npm --prefix frontend run dev` with the existing Vite fixtures for local editor iteration.
Run `npm --prefix frontend run typecheck` and `npm --prefix frontend run test:unit` while editing.
Run mobile WebKit browser tests through `make check`; Playwright owns its Vite server and port.
When an imported backend contract changes, update `studio/contracts.py` and `frontend/src/contracts.ts`, then run `make fixtures`.

## Protocol (`custom_components/ha_govee_led_ble/protocol/**`, `custom_components/ha_govee_led_ble/models/*/*.ksy`, `scripts/generate-kaitai.sh`)

Use the [protocol authority in CONTRIBUTING](CONTRIBUTING.md#capability-and-protocol-authority).
Edit Kaitai sources, not generated Python; similar byte layouts alone do not establish equivalent behaviour.
Run `make protocol` after `.ksy` changes and `make verify-protocol` to independently regenerate and compare all schemas.
Keep uncertain bytes opaque (`unknown_*`) without invented validation; a model's evidence lives on the model, not in a folder.

## Agent-specific reminders

- Use the [PR template](.github/PULL_REQUEST_TEMPLATE.md) for new-model work.
- Keep local rebase recovery refs outside `refs/heads/` and use `--no-update-refs` from the first invocation.
  Preserve Git's generated `update-ref` commands in an active rebase.
- Follow the [release candidate guide](docs/release-candidates.md) for hardware qualification.
