# Models

What a model is made of, and the evidence each part needs. The [architecture](rebuild/architecture.md) owns the
design; this page owns the files. Examples: `models/h617a/` (one rule, three outcomes), `models/h618a/` (a labelled
deviation), `models/h6199/` (protocol-ID rules, video and a second command language).

## A model's files

A model adds data only. The registry finds `models/<sku>/` and `make protocol` finds its `.ksy`; no test or build list
is edited.

| File | What it holds |
|---|---|
| `models/<sku>/__init__.py` | `MODEL`: typed data, no logic. Everything it may say is in `models/vocab.py`. |
| `models/<sku>/<sku>.ksy` | Every frame the lamp takes and sends, built from `protocol/blocks/`. |
| `models/<sku>/scenes.json` | Its scene catalogue, or none: `Scenes.catalogue` may name a model it shares one with. |
| `models/<sku>/studio.json` | What Effect Studio offers it, if anything. |
| `manifest.json` | Its Bluetooth name matchers. The discovery test prints the exact lines. |
| `tests/contract/fixtures/<sku>_effects.json` | Its effect names, one identity per distinct rule outcome, under `identities`. |

Anything else is a **shared change**: a block, writer, converter, `Model` field, rule condition or runtime behaviour.
Make it generic and name it for what it does, never for a model. No SKU appears in `protocol/`, `runtime/`,
`effects/`, `studio/`, the HA layer or the panel.

## Evidence for each part

- **Protocol IDs:** every one the reference lists for the model's product type.
- **Rules:** one per version check that changes what the lamp takes (firmware, hardware, protocol ID, Wi-Fi versions).
  `mirrors` says in plain words which check it copies. Where we follow a real lamp against the reference, the text
  starts "Deviation:" with the evidence, and `known-problems.md` lists it.
- **Capabilities:** granted only by evidence, listed explicitly. One that some lamps lack is removed by a rule.
- **Confirmation:** `STANDARD_CONFIRM` unless the lamp differs. Prefer a read the lamp answers; `ACK` only for
  write-only values or where a read costs too much (one comment says why). Segment colour temperature is always
  confirmed by segment pages.
- **Schema:** every command, query and reply the reference has for the lamp, not only the ones a capability uses.
  Unknown bytes stay opaque (`unknown_*`), with no invented validation. Never edit `protocol/generated/`.
- **Shared parts come from `vocab`** (`STANDARD_CONFIRM`, `STANDARD_MUSIC_MODES`, `MUSIC_PALETTE`); never copy them.

## Rules of the form

- A setting a rule gives stays at its default on the model and comes from one rule only. Rules may not change status
  reads, retained palette or pacing.
- A rule mentions only what matters to it. Its `otherwise` is a real outcome, never a catch-all for unknown lamps.
- Names say what a thing is ("scene format 1", "full scene layer options"), never a version label or a model.
- Name meaningful literals (`_IC_COUNT = 15`); tables of wire values are data. Comments only for a why the data cannot
  show.

## Done

`tests/models` (the checker, and its byte records) and the effect-name contract pass for the model; then the whole suite and
`make check-lint check-static`.
