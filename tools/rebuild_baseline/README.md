# Rebuild baseline (temporary)

Wire bytes and status decoding produced by the pre-8.0 backend, kept only so the rebuilt backend can be compared against it.
Delete this directory once the rebuild has been compared.

## Regenerate and compare

```sh
make protocol                                            # generated Kaitai code is required
uv run python -m tools.rebuild_baseline.capture          # rewrite baseline.json
uv run python -m tools.rebuild_baseline.capture --check  # exit 1 if the current code differs
git diff --word-diff tools/rebuild_baseline/baseline.json
uv run python -m tools.rebuild_baseline.capture --compare OLD.json  # per SKU, identity and intent: what differs from OLD.json
```

The capture imports the code it runs beside, so the committed `baseline.json` comes from master's tree, pinned by `master_commit`:
copy this directory into an unpacked tree of that commit (`git archive <commit> | tar -x -C "$MASTER"`, then `make -C "$MASTER" protocol`),
run the capture there with master's virtual environment, and copy `baseline.json` back.
`--compare` takes the earlier file's path and exits 1 when anything differs.

Output is deterministic (sorted keys, one line per intent or frame), so a plain diff shows each changed intent.
After the rebuild, point `capture.py` at the new entry points and run `--check`, or regenerate and review the diff.

## A model's goldens from master

`studio_facts.py` writes a model's `studio.json`; `effect_names.py` writes its `tests/contract/fixtures/<sku>_effects.json`.
Both import master's code, so run them against an unpacked master tree with master's virtual environment:

```sh
git archive master | tar -x -C "$MASTER"                 # an empty scratch directory
make -C "$MASTER" protocol
cd "$MASTER"
PYTHONPATH=. "$VENV/bin/python" "$REBUILD/tools/rebuild_baseline/studio_facts.py" H617A out.json
PYTHONPATH=. "$VENV/bin/python" "$REBUILD/tools/rebuild_baseline/effect_names.py" H617A \
  fw1.06.10-hw1.00.05=,,1.06.10,1.00.05 > effects.json  # LABEL=protocol_type,protocol_code,firmware,hardware[,wifi_firmware,wifi_hardware]
```

Both reproduce the content of H617A's committed files (key order aside).

## Contents

- `master_commit`: the master commit the bytes were captured from.
- `full`: every SKU in master's `MODEL_PROFILES`. `declared` holds every intent for the declared profile.
  Each intent holds builder `frames` (hex), `wire` when the coordinator's outbound transform changes them, `admission` when `require_profile_packet` rejects a frame, or `error` (exception class and message) when the builder rejects the intent.
  `revisions` resolves `device_profile` for each identity in `identities.py` and stores only the intents that `changed` or were `removed` from the declared result.
  An identity is a protocol ID, firmware, hardware and, where master reads it, the original-controller flag. Each SKU has `unidentified` plus one identity on each side of every boundary in master's own revision logic for it; labels name the values.
  A SKU whose revision logic reads nothing has `unidentified` only. H617A, H618A and H6199 keep their earlier labels.
- `decoding`: AA/EE status literals found in `tests/`, decoded for H617A, H618A, H6199 and their identities by `decode_status_frame_result`.
  Results include `status_is_authorized`, plus `parse_color_mode` for colour or mode replies (the coordinator gates this with `supports_color_mode_readback`) or the Kaitai fields for other domains.
  Short literals are zero-padded to 19 bytes and given an XOR checksum. Frames that no decoded profile would authorise with a known domain are dropped.

Intents only appear when the profile exposes them: power, brightness (0, 1, 50, 100), RGB, Kelvin (min, mid, max, below min, off-grid), segment colour, brightness and Kelvin, the first and middle scene plus the first of each catalogue shape, one effect template per category and content type, each music mode with coordinator defaults, video modes and settings, status and identity queries, boolean controls and power-on behaviour.
`geometry.*` repeats segment, scene, effect and music intents for installed IC-count or configured-string geometry.

## Limits

- Notification handling beyond the parser: expectation matching, state application, brightness wire-range decoding and acknowledgements are not covered.
- Recovery and restoration sequences, multi-step coordinator transactions, retries, pacing and timing are not covered.
- Legacy encryption and other session-dependent transforms are excluded; `wire` is the plaintext after the profile transform.
- The listed identities cover master's revision boundaries with representative values, not every value; hardware bands are sampled at each edge. Intents use fixed representative values, not every value.
- Static RGB and video effect templates compile to semantic state, which is recorded as JSON instead of bytes.
- Entity-layer conversions (for example Home Assistant brightness 0-255 to percent) and stored user defaults are not exercised.
