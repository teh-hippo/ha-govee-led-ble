# Historical byte baseline

The replay grades historical commands only.  Captured status decoding is not graded.
Check lamp replies separately in [the model tests](../../tests/models/test_replies.py).

## Replay the baseline

Run `uv run --no-sync pytest tests/models/test_baseline.py -q` after generating the protocol code
with `make protocol`. The test replays the committed `baseline.json`; it does not run the capture.
[`expectations/`](expectations/) keeps the reviewed differences, ungraded records and unresolved identities separate from the captured master bytes.

## Grading and retention

The replay covers recorded identities as part of `make check`.
Before waiving a difference, settle that identity's [active page](../../docs/evidence.md#find-the-active-page).  Fix implementation mistakes.  Document proven
historical disagreements in [`KNOWN_FAILURES`](expectations/) with a specific reason.
Only one exception may match a graded record.  Use `=` for an exact label or command: `=brightness.1`
does not also match `brightness.100`.  Split overlapping firmware ranges rather than relying on rule order.
Obtain approval for `UNGRADED`.  Never exempt a case just to pass a test.
Keep the baseline until equivalent protection has been demonstrated and its removal explicitly agreed.

Known limits:

- The [reply tests](../../tests/models/test_replies.py) check mode identities, including combined status.  They do not establish that the expected mode is correct.
  A command and its reply need not have the same layout.
- No historical identity retained its Bluetooth name, so replay cannot grade name-based selection; model tests
  cover each name form.
- An identity the reference does not admit is [graded on that refusal](../../tests/models/test_baseline.py), not on bytes.
  Keep the name-chosen controller's byte records and test the admissible names separately.
- The baseline keeps its recorded labels (`baseline.json` "revisions": version labels such as `fw1.06.00-hw1.00.02`, and `pact…`);
  `tests/models/test_baseline.py` maps each to an identity from its recorded context.
- [The inventory](identities.py) pins the historical commit, SKUs, revision labels and
  identity inputs, including models not yet registered.  Missing expected records are a coverage defect.
  Replay applies to registered historical models only.  For a genuinely new SKU, record release tag and branch
  history checks in [`NEW_MODELS`](../../tests/models/test_baseline.py), with [independently reviewed](../../docs/review.md)
  reference evidence, expected success frames and a specific refusal.  Never derive expectations from runtime output.
- Protocol-ID-only records still wait for firmware and hardware.

## Regenerate and compare

Run all capture commands from an unpacked export of the exact `master_commit` in `baseline.json`, not from this
checkout. Unpack it into an empty directory (`git archive <commit> | tar -x -C "$MASTER"`), run
`make -C "$MASTER" protocol` and copy this tool directory there. Enter `$MASTER` and use master's Python environment.
The tool checks the tree before it reads any command-line flag.

```sh
uv run python -m tools.rebuild_baseline.capture                    # rewrite baseline.json
uv run python -m tools.rebuild_baseline.capture --check            # exit 1 if capture differs from baseline.json
uv run python -m tools.rebuild_baseline.capture --compare OLD.json # show differences by SKU, identity and request
uv run python -m tools.rebuild_baseline.capture --audit            # list identities with distinct profiles but identical recorded commands
```

After regenerating, copy `baseline.json` back to this checkout and inspect `git diff --word-diff tools/rebuild_baseline/baseline.json`.
The capture refuses any tree whose digest differs from `MASTER_TREE_DIGEST`, the digest of that commit's export
(the integration, the Kaitai sources and `tests/`, which supplies the decoding frames; without generated code, the bundled frontend or bytecode), and any whose generated protocol code differs from `GENERATED_DIGEST`; the refusal prints the digest it found.
`--compare` takes the earlier file's path and exits 1 when anything differs, including the format.
Against a file of another format it compares only the byte fields, and it checks an older file's `hashes` against the new declared records.
A SKU with a master revision policy that `identities.py` does not list stops the capture.

Output is deterministic (sorted keys, one line per intent or frame), so a plain diff shows each changed intent.

## Contents

- `master_commit`: the master commit the bytes were captured from.
- `full`: every SKU in master's `MODEL_PROFILES`. `declared` holds every intent for the declared profile.
  Each intent holds the request's `args` (what the grader replays), builder `frames` (hex), `wire` when the coordinator's outbound transform changes them, `admission` when `require_profile_packet` rejects a frame, or `error` (exception class and message) when the builder rejects the intent.
  A compiled template or video profile keeps its semantic `settings` instead of `frames`.
  Only master's validation errors (`ValueError`, Kaitai validation) are refusals. Any other exception is a fault in master's code: the capture stops unless `KNOWN_MASTER_FAULTS` lists it with a reason, and the record has `outcome` `master_fault` and is not graded.
  Its `outcome` is `sent` or `refused`; a refused intent also holds the first `refusal` reason. A video setting is refused when master's video gates (`video_applicability`) do not support it for the identity's firmware, hardware, Wi-Fi versions and protocol ID.
  `identity_independent` marks a SKU whose output reads no version or protocol ID.
  `revisions` resolves `device_profile` for each identity in `identities.py` and stores only the intents that `changed` or were `removed` from the declared result.
  An identity is a protocol ID, firmware, hardware, the Wi-Fi chip's versions and, where master reads them, the name-chosen controller qualification (`name`, or `versions` with the plaintext marker where the profile needs one; the capture resolves it as the coordinator does) and which of firmware and hardware were entered by hand.
  Each SKU has `unidentified` plus one identity on each side of every boundary in master's own revision logic for it, and identities that move one input at a time; labels name the values.
  A SKU whose revision logic reads nothing has `unidentified` only.
- `decoding`: AA/EE status literals found in `tests/`, decoded for H617A, H618A, H6199 and their identities by `decode_status_frame_result`. The grader reads only `full`, never `decoding`.
  Results include `status_is_authorized`, plus `parse_color_mode` for colour or mode replies (the coordinator gates this with `supports_color_mode_readback`) or the Kaitai fields for other domains.
  Short literals are zero-padded to 19 bytes and given an XOR checksum. Frames that no decoded profile would authorise with a known domain are dropped.

Intents only appear when the profile exposes them: power, brightness (0, 1, 50, 100), RGB, Kelvin (min, mid, max, below min, off-grid), segment colour, brightness and Kelvin, the first and middle scene plus the first of each catalogue shape, one effect template per category and content type, each music mode with coordinator defaults, video modes and settings, status and identity queries, boolean controls, power-on behaviour, DreamView commands and reads, low blue light and installation commands (IC refresh, configured strings).
The last three families exist so that a revision which changes only them (H605C protocol 1/1 against 1/2, H6072 firmware 2.04.06 against 2.04.07, H705A's installation operations) shows in a recorded command; `--audit` lists the identities no command still tells apart (read-back grammars, effect workflows and similar).
`geometry.*` repeats segment, scene, effect, music, whole-lamp RGB and Kelvin and segment-query intents for every installed geometry: the IC counts in `INSTALLED_IC_COUNTS` (master's layout cases and each side of the music boundary) and every configured-string count.

## Limits

- Notification handling beyond the parser: expectation matching, state application, brightness wire-range decoding and acknowledgements are not covered.
- Recovery and restoration sequences, multi-step coordinator transactions, retries, pacing and timing are not covered.
- V1 and V2 encryption and other session-dependent transforms are excluded; `wire` is the plaintext after the profile transform.
- The listed identities cover master's revision boundaries with representative values, not every value; hardware bands are sampled at each edge. Intents use fixed representative values, not every value; each record keeps the values it used.
- A configured-versions identity (H6102) is captured as the coordinator's authorisation resolves it: the entered versions count only on the protocol IDs the profile lists.
- Video gates are evaluated with every identity field confirmed; the camera-health refusal is not covered.
- Static RGB and video effect templates compile to semantic state, which is recorded as JSON instead of bytes.
- Entity-layer conversions (for example Home Assistant brightness 0-255 to percent) and stored user defaults are not exercised.
