# Migrating a model

How to bring one SKU from master into the rebuild. Read [AGENTS.md](../../AGENTS.md) and the three documents it lists
first: they win over this page. H617A is the worked example at the end.

## What you start from

| Input | Where | What it is |
|---|---|---|
| Byte baseline | `tools/rebuild_baseline/baseline.json`, `full[<SKU>]` | The target: every intent's bytes for each recorded identity. `declared` holds every intent; each `revisions` entry holds only what changes for that identity. If your SKU is only under `hashes`, stop: its full baseline must be captured first. |
| Master's model | `git show master:custom_components/ha_govee_led_ble/const.py` (`_<SKU>_PROFILE`, its revision policy `_<sku>_revision_policy`), `tools/ble/kaitai/` (and `speculative/`), `scene_catalogues/<SKU>.json`, `manifest.json` | What users have today. Evidence, not design: carry nothing over unreviewed, and none of its names. |
| The reference | Outside the repo; your task gives its location | How the lamp really behaves: protocol IDs, version checks, frames. Study it before deciding anything. Never name it, quote its code or say how it was read, in any file or message. |
| Goldens from master | `tools/rebuild_baseline/studio_facts.py`, `effect_names.py` (see its README) | Produce `studio.json` and the effect-name fixture exactly as master would. |
| Shared vocabulary | `models/vocab.py` | Everything a model may say. Read it whole before writing a model. |
| Examples | `models/h617a/`, `models/h618a/`, `models/h6199/` | The pattern to copy. H618A shows a rule with three layouts and a labelled deviation; H6199 shows protocol-ID rules, video and a second command language. |

## What a model adds

Only these, all data: no test or build list is edited. The registry finds `models/<sku>/` and `make protocol` finds
its `.ksy` by themselves.

1. `models/<sku>/__init__.py`: `MODEL`, typed data (no logic).
2. `models/<sku>/<sku>.ksy`: the SKU's schema, built from `protocol/blocks/`.
3. `models/<sku>/scenes.json`: master's `scene_catalogues/<SKU>.json`, byte for byte. Skip it if the model has no
   scenes, or point `Scenes.catalogue` at the folder whose catalogue it shares.
4. `models/<sku>/studio.json`: the output of `studio_facts.py`, unedited. Only if master offers Effect Studio for it.
5. `manifest.json`: the SKU's `bluetooth` matchers. The discovery test prints the exact lines to add.
6. `tests/contract/fixtures/<sku>_effects.json` from `effect_names.py`, one identity per distinct rule outcome, taken
   from the baseline's revisions. The tool records each identity under `identities`.
7. Wi-Fi versions, only if a rule reads them: the baseline revision's `context` carries `wifi` (`capture.py` writes
   it), and `effect_names.py` takes them after the hardware version.

Anything else is a **shared change**: a new block, writer, converter, `Model` field, rule condition or runtime
behaviour. Make it generic, name it for what it does (never for a model), keep SKU names out of `protocol/`,
`runtime/`, `effects/` and the HA layer, and list it in your report. That is where review looks hardest.

## Steps

1. **Read the target.** List the SKU's baseline intents, its identities (firmware, hardware, protocol ID) and what
   each identity changes or removes. Records with `error` must be refused; `wire` is what goes out when it differs
   from `frames`.
2. **Reference first.** Find the SKU's product type, the protocol IDs it lists, and every version check that changes
   what the lamp takes. Each check becomes one `Rule`; its `mirrors` text says in plain words which check it copies.
   Compare with master's revision policy: where they disagree, the reference wins unless a real lamp says otherwise.
3. **Schema.** Copy the closest model's `.ksy` (`diff` H617A and H618A to see how little differs) and admit exactly
   the commands, queries and replies this lamp has. Unknown bytes stay opaque (`unknown_*`), with no invented
   validation. Run `make protocol`.
4. **Model.** Fill `MODEL` from the target and the reference: protocol IDs, capabilities, confirmation evidence,
   commands, status, music, scenes, video, rules, Studio categories, `confirmation_issue` and `experimental` (as master
   marks it).
5. **Data and goldens.** Add `scenes.json`, `studio.json`, the manifest matchers and the effect-name fixture.
6. **Compare.** Run the narrow tests until they pass, then everything:

   ```sh
   .venv/bin/python -m pytest tests/models tests/contract -q -k <SKU>
   .venv/bin/python -m pytest tests -q
   make check-lint check-static
   ```

## Done means

- Every baseline record for the SKU matches byte for byte (`tests/models/test_baseline.py`), and the checker
  (`tests/models/check.py`) reports nothing.
- Effect names and aliases match the golden for every identity.
- The whole suite, lint, format, mypy and the frontend checks pass.
- Your report lists any shared change, any baseline record you could not match and why, and every place you followed
  master or a lamp against the reference (each also a labelled rule and a `known-problems.md` entry).

Never edit `baseline.json`, a golden by hand, or a test to make it pass. If a record cannot match for a principled
reason, stop and report it.

## Pitfalls

- **Old names.** Master's words (pact, grammar, profile, revision, variant, modern, legacy, the `rgbic_scene_v0` style
  of flag) never come over. Name things for what they are: "scene format 1", "full scene layer options".
- **Capabilities are granted by evidence only.** List them explicitly; a cap master lacked needs evidence, and a cap
  some identities lack is removed by a rule, not left on.
- **Every capability has confirmation evidence.** `STANDARD_CONFIRM` gives the usual evidence; pass `confirm` only
  where the lamp differs. Prefer a read the lamp answers; `ACK` only for write-only values or where a read costs too
  much (say why in one comment). Segment colour temperature is always confirmed by pages.
- **Shared parts come from `vocab`:** `STANDARD_MUSIC_MODES`, `MUSIC_PALETTE`, `STANDARD_CONFIRM`. Never copy them.
- **A setting a rule gives** stays at its default on the model (or, if required, one of the rule's own outcomes) and
  is given by one rule only. Rules may not change status reads, retained palette or pacing.
- **Rules use only what matters.** If firmware does not matter for a feature, no rule mentions it. A rule's
  `otherwise` is a real outcome for that setting, never a catch-all for unknown lamps.
- **Most of master's profile fields have no counterpart.** Upload acknowledgements, idle timeouts and retries are now
  shared runtime behaviour. If a field changes bytes the baseline shows it; if not, leave it out and say so.
- **No magic numbers.** Name repeated or meaningful literals (`_IC_COUNT = 15`); tables of wire values are data.
- **Comments only for a why the code cannot show.** No history, no "previously", no mention of earlier releases.
- **Never edit generated code** (`protocol/generated/`); edit the `.ksy` and run `make protocol`.

## Worked example: H617A

Files: [`__init__.py`](../../custom_components/ha_govee_led_ble/models/h617a/__init__.py),
[`h617a.ksy`](../../custom_components/ha_govee_led_ble/models/h617a/h617a.ksy), `scenes.json` (master's catalogue,
unchanged), `studio.json` (`studio_facts.py H617A`, unedited), fixture `h617a_effects.json` (`effect_names.py` for
firmware 1.06.10 and 1.05.00 on hardware 1.00.05: one identity on each side of the scene-format rule).

| Decision | Why |
|---|---|
| `protocol_ids={(10, 1)}` | Its one supported protocol ID (architecture §3.1). The baseline recorded none, so no rule uses it. |
| Caps: power, brightness, RGB, Kelvin, segment RGB, brightness and Kelvin, scene, music, DIY, layered | Each is a master feature with baseline bytes behind it; nothing is added. |
| `confirm` left at `STANDARD_CONFIRM`: RGB and Kelvin by `ACK`, the rest by a read | Whole-strip colour would need five page reads, a second per change; the poll re-reads them. Segment values are confirmed by pages, modes by the colour mode reply. |
| `StandardCommands(segments=15, kelvin=KelvinTable(2000, 9000))` | 15 segments and the 2000–9000 K range, as the baseline's segment and Kelvin intents show. |
| `StandardStatus(..., segment_group_size=3, retained_palette=True)` | Five pages of three segments. During scenes and music the pages report the static colours, so they are kept, not trusted as the effect. |
| `Music` modes with codes and preset bodies | Codes from the `music.*` selectors; each body is the upload the baseline sends before the selector. The shared palette is one named constant. |
| One rule for scenes, three outcomes | Master's revision policy and the reference agree: scene format 1 needs firmware 1.06.00 and hardware 1.00.02; full scene layer options need hardware 1.00.03. Below that, format 0 only. Named for what they are. |
| `studio_categories={"effects", "multi_layered", "advanced"}` | Master offers those Studio categories for it. |
| `confirmation_issue=443` | The model's support request, linked from setup and Studio. |
| `.ksy` admits gradual, light count and IC count | Frames the lamp takes and sends; the schema documents the device even where no capability uses them yet. |
| Not carried: idle timeout, upload-ACK flags, retry flags, light-count diagnostics, selector domains | Shared runtime behaviour now, or no bytes behind them. |
