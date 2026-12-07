# Agent instructions for `ha-govee-led-ble`

## What owns the design

On the `rebuild` branch (the 8.0 rebuild), read these before planning; earlier ones win:

1. [Compatibility contract](docs/rebuild/compatibility-contract.md): what users keep.
2. [Architecture](docs/rebuild/architecture.md): principles (§1), layers, terms and decisions.
3. [Known problems](docs/rebuild/known-problems.md): what is knowingly wrong; check it before changing an area.

A model's files and the evidence each needs: [Models](docs/models.md). Adding, repairing or affirming one: the
`govee-model` skill.

[`CONTRIBUTING.md`](CONTRIBUTING.md) owns the development workflow, commands and
[code standards](CONTRIBUTING.md#code-standards); every change meets the standards. Its Architecture section and the
`govee-rc` and `govee-resolve` skills describe master until rebuild lock-in: never use them for design here.

## Commands

Use the [Makefile targets](CONTRIBUTING.md#development). While iterating, run the narrowest pytest target
(`.venv/bin/python -m pytest tests/<path> -q`) serially; before finishing, `make check-lint check-static` and the
whole suite. Say which checks you could not run.

## Backend (`custom_components/**/*.py`, `tests/**/*.py`)

Trace every caller of what you change. Tests drive the fake lamp or HA services, never private members.

## Frontend (`frontend/**`)

Iterate with `npm --prefix frontend run dev`; run `npm --prefix frontend run typecheck` and `test:unit` while editing.
When a backend contract the editor imports changes, update `studio/contracts.py` and `frontend/src/contracts.ts`.

## Protocol (`protocol/**`, `models/*/*.ksy`, `scripts/generate-kaitai.sh`)

Kaitai is the protocol truth: edit `.ksy` sources, never generated Python. Run `make protocol` after `.ksy` changes and
`make verify-protocol` to regenerate independently and compare. Keep uncertain bytes opaque (`unknown_*`) without
invented validation.

Work out how a lamp behaves from the reference first, thoroughly: its frames, when it reads and writes, what it
trusts, how it tells variants apart, always on the code the lamp reaches
([reference code that counts](docs/models.md#reference-code-that-counts)). That is the foundation; improve on it
only deliberately, saying how and why.
Reverse engineering the protocol always comes before guessing or testing by trial.

## Git

Keep local rebase recovery refs outside `refs/heads/` and use `--no-update-refs` from the first invocation.
