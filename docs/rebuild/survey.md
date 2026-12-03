# Rebuild survey: SKUs, Kaitai, model-specific code, identity and HA norms

Snapshot: `master` @ `7c8d2f9e` (2026-12-03). Read-only survey for the planned `models/<sku>/` architecture.
Numbers come from importing `const.MODEL_PROFILES` against freshly generated protocol output, plus greps over
`custom_components/ha_govee_led_ble/` and `tools/ble/kaitai/`. Nothing here is a design decision.

Headline numbers:

| Item | Count |
| --- | --- |
| SKUs in `MODEL_PROFILES` | 48 (36 Supported, 12 Experimental) |
| `ModelProfile` fields | 200 |
| Distinct grammar names in base profiles | 45 (plus 19 revision-only variants such as `H6125-legacy`) |
| Distinct `status_grammar` values in base profiles | 41 for 48 SKUs |
| Distinct `command_grammar` values | 15 (19 SKUs use `H617A`) |
| Grammar traits in `_GRAMMAR_TRAITS` | 93, and 58 are used by only one grammar |
| Revision policies (`_MODEL_REVISION_POLICIES`) | 31 ids registered for 35 SKUs |
| `.ksy` schemas | 221: 25 top-level, 196 under `speculative/`; 209 runtime roots |
| Python LOC, integration only (excluding generated code) | ~71.6k: coordinator* 16.2k, effect_* 25.3k, protocol_* 6.0k, const 6.4k |

---

## 1. Capability matrix

### 1a. Grammar fields per SKU

Columns: St = support (S = Supported, E = Experimental); cmd/ack/status/bulk/set/eff/mus = command, command_ack, status,
bulk_status, setting, effect, music grammar; ext = extended_static; proj = projector; vid/vctl = video / video_control;
dv = dreamview; codec = `native_effect_codec`. `-` = None. `H617A` is the de facto "base" grammar.

| SKU | St | Product | cmd | ack | status | bulk | set | eff | mus | ext | proj | vid | vctl | dv | codec |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| H1771 | S | Wallwash table lamp | H1771 | H617A | H1771 | H1771 | H1771 | H1771 | H1771 | - | - | - | - | - | h1771 |
| H1A42 | S | Strip Light 2 | H617A | - | H1A42 | - | - | H617A | H1A42 | - | - | - | - | - | - |
| H1A43 | E | Strip Light 2 | H617A | - | H1A43 | - | - | H617A | H1A42 | - | - | - | - | - | - |
| H1AB2 | S | COB strip 2 | H1AB2 | H617A | H1AB2 | - | H1AB2 | H1AB2 | H1AB2 | - | - | - | - | - | h1ab2-accumulation |
| H600A | S | Bulb | H600A | H600A | H600A | - | - | H617A | - | - | - | - | - | - | - |
| H601C | S | Downlight | H601C | H617A | H601C | - | - | H617A | - | - | - | - | - | - | - |
| H6020 | E | Table lamp (JBL) | H617A | H60A6 | H6020 | - | - | H6020 | - | - | - | - | - | - | h6020-stock-scenes |
| H6022 | E | Table lamp 2 | H617A | H617A | H6022 | - | - | H6022 | H6022 | - | - | - | - | - | h6022-opaque-scenes |
| H6046 | S | TV light bars | H6046 | H6046 | H6046 | - | H6046 | H6046 | H6046 | - | - | - | - | - | - |
| H6053 | E | TV light bars | H6046 | H6053 | H6053 | - | H6046 | H6053 | H6046 | - | - | - | - | - | - |
| H605C | S | TV backlight T2 | H6099 | - | H605C | - | H607C | H617A | H6199 | - | - | H605C-video | H6199 | H6199 | - |
| H6072 | S | Floor lamp | H6072 | H617A | H6072 | - | H6072 | H617A | H6072 | - | - | - | - | - | - |
| H6076 | S | Floor lamp (Lyra) | H617A | - | H6076 | - | - | H617A | H6076 | - | - | - | - | - | - |
| H607C | S | Floor lamp 2 | H607C | H607C | H607C | - | H607C | H607C | H607C | - | - | - | - | H607C | h607c-zoned |
| H6093 | E | Star projector | H600A | H600A | H6093 | - | H6093 | H6093 | - | - | H6093 | - | - | - | h6093-projector |
| H6097 | S | TV backlight 3 Lite | H6099 | H617A | H6097 | - | H6097 | H6099 | H6097 | - | - | H6099 | - | H6099 | - |
| H6099 | S | TV backlight 3 Lite | H6099 | - | H6099 | - | - | H6099 | - | - | - | H6099 | - | H6099 | - |
| H60A1 | S | Ceiling light | H617A | H617A | H60A1 | H60A | - | H617A | - | - | - | - | - | - | - |
| H60A6 | S | Ceiling light Pro | H617A | H60A6 | H60A6 | H60A | H60A6 | H60A6 | - | - | - | - | - | - | h60a6 |
| H60B0 | S | Uplighter floor lamp | H60B0 | H60B0 | H60B0 | - | H60B0 | H60B0 | H60B0 | - | - | - | - | - | h60b0 |
| H60B2 | S | Tree floor lamp | H617A | H617A | H60B2 | - | H60B2 | H60B2 | H60B2 | - | - | - | - | - | h60b2-palette |
| H6102 | S | Strip | H617A | - | H6102 | - | - | H617A | - | - | - | - | - | - | - |
| H6117 | E | Strip | H617A | H6125 | H6117 | - | - | H617A | - | - | - | - | - | - | - |
| H6125 | S | Strip | H617A | H6125 | H6125 | - | - | H617A | - | - | - | - | - | - | - |
| H6127 | S | DreamColor strip | H617A | H6125 | H6125 | - | - | H617A | - | - | - | - | - | - | - |
| H612A | S | RGBIC+W strip | H617A | H617A | H612A | - | H612A | H617A | H617A | H612A | - | - | - | - | - |
| H6138 | S | RGB strip | H6181 | H6181 | H6139 | - | - | H6181 | - | - | - | - | - | - | - |
| H6139 | E | RGB strip | H6181 | H6181 | H6139 | - | - | H6181 | - | - | - | - | - | - | - |
| H6159 | S | RGB strip | H6181 | - | H6159 | - | - | H6181 | - | - | - | - | - | - | - |
| H6179 | E | RGB TV backlight | H6179 | - | H6179 | - | - | H6179 | - | - | - | - | - | - | - |
| H617A | S | Strip | H617A | - | H617A | - | - | H617A | - | - | - | - | - | - | - |
| H617C | S | Strip | H617A | - | H617C | - | - | H617A | - | - | - | - | - | - | - |
| H617E | S | Strip | H617A | - | H617A | - | - | H617A | - | - | - | - | - | - | - |
| H617F | S | Strip | H617A | - | H617A | - | - | H617A | - | - | - | - | - | - | - |
| H6181 | S | RGB TV backlight | H6181 | H6181 | H6181-modern | - | - | H6181 | - | - | - | - | - | - | - |
| H6182 | S | RGB TV backlight | H6181 | - | H6182-modern | - | - | H6181 | - | - | - | - | - | - | - |
| H618A | S | RGBIC strip | H617A | H617A | H618A | - | - | H617A | - | - | - | - | - | - | - |
| H6199 | S | DreamView T1 | H6199 | - | H6199 | - | - | H6199 | - | - | - | H6199 | - | H6199 | - |
| H619A | S | RGBIC Pro strip | H617A | H617A | H619A | - | - | H617A | - | - | - | - | - | - | - |
| H61E5 | E | COB strip Pro | H617A | - | H61F5 | - | - | H617A | H61F5 | - | - | - | - | - | - |
| H61F5 | S | Strip Light 2 Pro | H617A | - | H61F5 | - | - | H617A | H61F5 | H61F5 | - | - | - | - | - |
| H66A0 | S | TV backlight 3 Pro | H6099 | - | H66A0 | - | - | H6099 | H66A0 | - | - | H66A0-video | H6099 | H6099 | - |
| H7020 | S | Outdoor string | H7020 | - | H7020 | - | - | H617A | H7020 | - | - | - | - | - | - |
| H7025 | S | Outdoor string | H617A | - | H7025 | - | H7025 | H617A | H7025 | - | - | - | - | - | h7025-a3-0x58 |
| H7029 | S | Bulb string | H7020 | - | H7020 | - | - | H617A | - | - | - | - | - | - | - |
| H705A | E | Permanent outdoor | H705A | H705A | H705A | - | - | H617A | H705A | - | - | - | - | - | - |
| H70C2 | E | Christmas string | H617A | - | H617A | - | - | H617A | - | - | - | - | - | - | - |
| H8604 | E | AI Sync Box (HDMI) | H6099 | - | H8604 | - | H8604 | H6099 | H8604 | - | - | H6099 | - | H6099 | - |

Revision-only grammar variants, selected by revision policy rather than the base profile: `H6053-legacy`, `H6072-legacy`,
`H6102-legacy/-intermediate`, `H6117-legacy`, `H6125-legacy/-intermediate/-modern`, `H6127-legacy/-intermediate`,
`H6181-modern`, `H6182-modern`, `H618A-legacy/-pact3`, `H619A-legacy`, `H6199-Pact1`, `H605C-video`, `H66A0-video`, `H8604-video`.

### 1b. Geometry, colour, features and identity

segs = logical `segment_count` (cap = `segment_count_capacity` when non-zero); ic = `physical_ic_count`/capacity.
Feat: R = RGB, Sc = scenes, D = DIY/custom effects, M*n* = *n* music modes, V = video, H*n* = HDMI inputs, DV*n* = DreamView
max sub-devices, P = projector. Identity flags: Q = `requires_qualified_identity`, PC = `requires_pact_confirmation`,
AP = `confirms_pact_from_advertisement`, MP = `reconciles_marker_pact`, PM = `allows_legacy_plaintext_marker`,
ENC = `requires_legacy_encryption`, CI = `configured_identity` (Pact chosen in config flow), PD = `profile_pact_dependent`,
EA = `resolve_profile_before_state_init`, W = in `PACT_WIRE_ROUTE_MODELS`, O = original pre-Pact `ihoment_` controller path.

| SKU | segs / ic | Kelvin | Feat | Sources / special | Rev. policy | Identity |
|---|---|---|---|---|---|---|
| H1771 | 4 / 4 | 1000-10000 | R Sc D M6 | 2 native sources; gradual; ops restricted | - | - |
| H1A42 | 5 / 12 | 1000-10000 | R Sc D M16 | gradual | - | - |
| H1A43 | 15 / 20 | 1000-10000 | R Sc M16 | gradual; no DIY | - | - |
| H1AB2 | 10 (cap10) / 50 | 1000-10000 | R Sc D M16 | strip calibration | - | - |
| H600A | 0 | 2700-6500 | R Sc D | whole bulb; idle 1.5 s | - | - |
| H601C | 0 | 2700-6500 | R Sc D | whole bulb | - | - |
| H6020 | 6 | 2200-6500 | R Sc | stock scenes only | - | - |
| H6022 | 15 / 210 | 2700-6500 | R Sc D M8 | opaque scene grammar | - | protocol_identity=H617A |
| H6046 | 10 / 10 | 2000-9000 | R Sc D M8 | left/right bars, swap bars | standard_pacts | PD |
| H6053 | 12 | 2200-6500 | R Sc D M8 | bars; legacy Pact 1/1 brightness 20-254 | h6053 | Q PC PD |
| H605C | 14 | 2000-9000 | R Sc D M4 V DV5 | video, gradual | h605c | PD |
| H6072 | 8 / 66 | 2000-9000 | R Sc D M12 | low blue light | h6072 | PD |
| H6076 | 7 / 14 | 2200-6500 (Pact-dependent) | R Sc D M12 | music by fw | h6076 | - |
| H607C | 13 / 144 | 2200-6500 | R Sc D M10 DV10 | pole/base zones | h607c | Q PD |
| H6093 | 0 | 2000-9000 | R Sc D P | 4 optical sources, local sound, laser | h6093 | MP PD; outbound transform |
| H6097 | 14 / 24 | 2000-9000 | R Sc D M11 V DV7 | - | standard_pacts | PD |
| H6099 | 14 | 2000-9000 | R Sc D M4 V DV7 | camera controls; encryption (spec.) | - | - |
| H60A1 | 14 | none | Sc D | white-only ceiling; bulk status | h60a1 | - |
| H60A6 | 13 / 133 | none | Sc D | panel/ring sources; bulk status | h60a6 | - |
| H60B0 | 9 / 9 | 2700-6500 | R Sc D M8 | top/side/bottom sources | h60b0 | Q PC PD |
| H60B2 | 3 / 3 | 2700-6500 | R Sc D M7 | 3 sources | - | ENC |
| H6102 | 15 / 60 | 2000-9000 | R Sc D M11 | limit, gradual | h6102 | CI EA |
| H6117 | 15 / 50 | 2000-9000 | R Sc D M11 | gradual | h6117 | PD |
| H6125 | 15 / 50 | 2000-9000 | R Sc D M11 | gradual | h6125 | - |
| H6127 | 15 / 50 | 2000-9000 | R Sc D M11 | gradual | h6127 | PD |
| H612A | 10 (cap10) / 20 | 2700-6500 | R Sc D M11 | extended static, strip calibration | h612a | Q PC PD |
| H6138 | 0 | 2000-9000 | R Sc D M4 | whole strip | h6139 | Q PC MP PD W O |
| H6139 | 0 | 2000-9000 | R Sc D M4 | whole strip | h6139 | Q PC MP PD W O |
| H6159 | 0 | 2000-9000 | R Sc D M4 | whole strip | h6159 | Q PC MP PD W O |
| H6179 | 0 | 2000-9000 | R Sc D M2 | custom command family, limit | h6179 | PD |
| H617A | 15 / 15 | 2000-9000 | R Sc D M11 | reference grammar | h617a | - |
| H617C | 15 / 30 | 2000-9000 | R Sc D M11 | gradual | h617c | - |
| H617E | 15 / 30 | 2000-9000 | R Sc D M11 | gradual | h617e_goods_type_70_scene | - |
| H617F | 15 / 45 | 2000-9000 | R Sc D M11 | gradual | h617f | - |
| H6181 | 0 | 2000-9000 | R Sc D M4 | whole backlight | h6181 | Q PC MP PM PD W O |
| H6182 | 0 | 2000-9000 | R Sc D M4 | whole backlight | h6182 | Q PC MP PD W O |
| H618A | 15 / 15 | 2000-9000 | R Sc D M11 | Pact 3 segment pages | h618a | PD |
| H6199 | 15 | 2000-9000 | R Sc D M4 V DV5 | Pact 1 wire route | h6199 | Q PC AP PD W |
| H619A | 10 / 20 | 2000-9000 | R Sc D M11 | gradual | h619a | - |
| H61E5 | 12 (cap12) / 36 | 2700-6500 | R Sc D M11 | gradual | standard_pacts | PD |
| H61F5 | 10 (cap20) / 50 | 2700-6500 | R Sc D M16 | extended static | h61f5 | PD |
| H66A0 | 14 / 90 | 2700-6500 | R Sc D M16 V DV10 | picture presets | - | - |
| H7020 | 30 | 2300-6700 | R Sc D M4 | configured strings (1,2), power-off memory | standard_pacts | EA |
| H7025 | 15 | 2700-6500 | R Sc D M10 | native 0x58 DIY | - | - |
| H7029 | 8 (cap24) | 2000-9000 | R Sc D | configured strings (8/16/23/24) | h7029 | Q PD EA |
| H705A | 9 (cap27) / 36 (cap108) | 2000-9000 | R Sc D M6 | configured strings 1-9, IC refresh | h705a | PD |
| H70C2 | 15 / 200 | none | R Sc D M11 | RGB-only string | - | protocol_identity=H617A |
| H8604 | 14 / 90 | 2000-9000 | R Sc D M4 V H4 DV10 | HDMI sync box | h8604 | PD |

Notes:

- Kelvin uses five shared ranges (`KELVIN_RANGE_*`); several are Pact-dependent (H6076, H6053).
- `effect_readback="diy_code_only"` applies to every DIY-capable SKU except H601C and H6020.
- Every SKU has its own scene catalogue (`scene_catalogues/*.json`, 48 files) and, for music, its own `*_MUSIC_VARIANTS`
  table in `music_semantics.py` (1,929 lines).

### 1c. Clusters by grammar combination (command, effect)

| Cluster | SKUs | Divergence inside the cluster |
|---|---|---|
| A. H617A command + H617A effect | H617A H617C H617E H617F H70C2 H618A H619A H6102 H6117 H6125 H6127 H612A H61E5 H61F5 H1A42 H1A43 H6076 H60A1 H7025 (19) | 15 different status grammars; music grammars H617A/H61F5/H1A42/H6076/H7025; ack H617A or H6125; H6102/H6117/H6125/H6127 rewrite the 33-frame to a "wire_write" dialect through `outbound_transform` |
| B. H6181 family | H6138 H6139 H6159 H6181 H6182 (5) | status H6139/H6159/H6181-modern/H6182-modern; all are Pact-wire-route, original-controller, palette music by hardware/firmware |
| C. H6099 display family | H6097 H6099 H66A0 H8604 (+ H605C with H617A effect) (5) | status all distinct; video H6099 / H66A0-video / H605C-video; music H6097/H66A0/H8604/H6199 |
| D. H7020 strings | H7020 H7029 | configured string counts; Pact gating on H7029 |
| E. H6046 bars | H6046, H6053 (H6053 effect/ack/status own) | H6053 legacy Pact-1/1 register brightness |
| F. Singletons | H1771 H1AB2 H600A H601C H6020 H6022 H6072 H607C H6093 H60A6 H60B0 H60B2 H6179 H6199 H705A | own command and/or effect grammar |

By **status** grammar the space barely clusters: only H617A/H617E/H617F/H70C2, H6125/H6127, H6138/H6139, H7020/H7029 and
H61E5/H61F5 share one. Status is the most fragmented area, yet its domains are mostly common (see 2c).

---

## 2. Kaitai inventory

### 2a. Top-level (non-speculative) schemas, 25

| Schema | Covers | Used by (grammar) | Imports |
|---|---|---|---|
| `govee_shared` | Shared types: rgb, brightness_block, movement, effect_layer, packed-value helpers, enums | everywhere (≈100 importers) | - |
| `govee_common` | diy_selector, music_selector, music_mode enum, a3_header | ≈40 importers | govee_shared |
| `govee_segment_page` | Parametrised AA A5 segment page `(segment_count, group_size, unused_must_be_zero)` | ≈40 status replies | govee_shared |
| `command_write` | 0x33 envelope: power, brightness, multi (scene/diy/music/static), gradual, A3 upload frame | H617A (cluster A) | govee_shared, govee_common, **speculative/h6127_wire_write** |
| `status_query` / `status_reply` | 0xAA query/reply: power, brightness, colour mode, fw, hw, Pact (0xEF), segments, IC count | H617A; query reused by H600A, H601C, H1AB2 | segment_page, common, **speculative/h617a_control_payload** |
| `scene_body`, `scene_type1_body`, `workshop_body` | A3 scene uploads, workshop layered scenes | H617A-family catalogues | shared, common |
| `diy_type03`, `diy_type04` | Painted/animated DIY bodies | H617A, H6099, H1AB2 paint | shared, common |
| `music_body`, `music_stream` | Music parameter body; stream marker | H617A family | shared, common, h617a_control_payload |
| `h601c_status_reply` | H601C status | H601C | shared |
| `h6020_scene_body`, `h6020_status_reply` | H6020 | H6020 | segment_page, status_reply |
| `h6022_music_body`, `h6022_music_write` | H6022 music | H6022 | common, shared |
| `h6199_*` (command_write/ack, status_query/reply, effect_upload, diy_selector, wifi_*) | H6199 | H6199 (wifi schemas are decode-only non-goals) | shared, speculative/h6199_control_payload |

### 2b. Speculative schemas, 196, by protocol area

Almost every Supported SKU's runtime depends on `speculative/` (209 runtime roots; only 7 schemas are not runtime: the
synthetic test schemas, Wi-Fi/timer/schedule bodies and two payload helpers). **The `speculative/` directory name no longer
tracks evidence status**, even though CONTRIBUTING says non-speculative schemas require evidence.

| Area | Files (pattern) | SKUs with own schema |
|---|---|---|
| Command write / wire write | `*_command_write`, `*_wire_write`, `*_legacy_write`, `*_static_write`, `*_extended_static_write` | H1771 H1AB2 H600A H601C H6046 H6053 H605C H6072 H607C H60A6(legacy) H60B0 H6102 H6117 H6125 H6127 H612A H6139 H6159 H6179 H6181 H6182 H6199-pact1 H61F5 H7020 H705A |
| Command ack | `*_command_ack`, `*_music_ack`, `h6199_upload_ack_payload` | H6046 H6053 H600A H607C H60A6 H60B0 H6099 H6125 H617A H617A-like H6181 H1771 H6072 H6076 |
| Status query | `*_status_query`, `*_legacy_query` | H1771 H6046 H6072 H607C H60B0 H6099 H6179 H6181 H7020 H705A |
| Status reply | `*_status_reply` (+ legacy/intermediate/modern/pact1/pact3) | 41 SKU variants plus 19 revisions |
| Bulk / control | `h60a_bulk`, `h1771_bulk`, `*_control`, `*_settings` | H60A1/H60A6/H607C/H6097/H60B2/H7025/H8604/H1AB2 all derive from `h60a_bulk` or `h607c_control` |
| Effect upload | `*_effect_upload`, `*_effect_frame` | H1771 H6022 H6046 H6053 H605C H607C H6099 H60B0 H60B2 |
| DIY / paint bodies | `*_diy_body`, `*_paint_body`, `h60b0_diy_v3` | H1771 H1AB2 H607C H60A6 H60B0 H60B2 H6179 H6181 H6182 H7025 |
| Scene bodies | `*_scene_body` | H6022 H607C H60B0 |
| Music | `*_music_write`, `*_music_body`, `*_music_parameters` | H1771 H1A42 H1AB2 H6046 H605C H6072 H6076 H607C H6097 H6099 H60B0 H60B2 H6181 H61F5 H66A0 H7025 H705A H8604 |
| Video / HDMI / DreamView | `*_video_*`, `*_dreamview*`, `h6093_projector`, `*_gradual` | H605C H607C H6099 H6199 H66A0 H8604, H6093 projector |
| Misc | `h6072_low_blue_light`, `h6179_schedule_write`, `h6099_onboard_timer_payload`, `h6099_wifi_provision_body`, `govee_encryption`, `govee_rgb_segment_page`, `synthetic_*` | - |

Import graph hubs inside `speculative/`, showing de facto shared blocks hidden under SKU names:

| Hub (SKU-named) | Imported by | De facto role |
|---|---|---|
| `h6102_status_reply` | H6072 H6076 H607C H60B0 H60B2 H6117 H6125(+3) H6127(+2) H7025 H705A | Common "RGBIC strip" status bodies |
| `h6125_status_reply` / `h6125_wire_write` | H6117 H6127 (all revisions) | DreamColor wire dialect |
| `h6181_command_write` / `h6181_status_reply` | H6139 H6159 H6182 | Whole-strip RGB family |
| `h60a_bulk` | H607C H60A6 H6097 H8604 (→ H60B2, H7025, H1AB2) | Bulk/settings register block |
| `h607c_control` | H60B2 H7025 | Native source control |
| `h6046_*` | H6053 | Bar family |
| `h6099_*` | H6097 H8604 H1AB2 (music params) | Display family |
| `h617a_control_payload` | `status_reply`, `music_body`, H6072/H6076/H6181/H7025 music | Core AA0F/control payload |
| `h6127_wire_write` | **`command_write` (top-level) and H1AB2** | A non-speculative schema imports a speculative one |
| `h619a_status_reply` | H618A (all revisions) | Shared strip status |

### 2c. What is common

| Aspect | Evidence | Building-block candidate |
|---|---|---|
| Frame | 20 bytes, header byte, opcode/domain byte, 17-byte body, XOR of bytes 0-18 (`_serialize_xor`, `_parse_xor_frame`) | `frame20` (header, op, body, xor) |
| Headers | `0xAA` query/reply (89 uses), `0x33` write (59), `0xA3` multi-frame upload, `0xA1` DIY upload (H6181/H6053 legacy), `0xEE`/`0xAC` acks | header enum |
| Status domains | across status schemas: 0x01 power (55), 0x04 brightness (53), 0x05 colour mode (53, named `colormode` 34 times and `colour_mode` 19 times), 0x06 firmware (53, two names), 0x07 hardware (53), 0xA5 segments (39) / 0xA2 legacy segments, 0x40 IC count, 0x20/0x21 subordinate, 0xEF Pact, 0xAE relative brightness, 0xA9 display setting | `status_core` with per-SKU domain extension |
| Mode codes | 0x04 scene, 0x0A DIY, 0x13 music, 0x15 static (0x0D/0x11 variants) | `mode` enum |
| Segment page | one parametrised type; 21 distinct `(count, group)` instantiations, plus `govee_rgb_segment_page` (RGB-only, 3 instantiations) | `segment_page(count, group, pad)` already exists |
| Brightness | percent vs register range (`brightness_wire_range`, e.g. 20-254); `PERCENT_BRIGHTNESS_STATUS_GRAMMARS` | converter, not schema |
| Uploads | A3 multi-frame: index byte, final 0xFF, `a3_header` + subtype | `a3_upload` |
| Effect content | `effect_layer`, `brightness_block`, `movement`, palette/rgb | `effect_layer` (shared) |
| Music selector | `govee_common::music_selector` + per-SKU codebook | selector block + per-SKU code table |
| Encryption | Advertisement `flags, 0x88EC magic, pact_type u2, pact_code u1`; V1/V2 session layers | `govee_encryption` (transport, not per SKU) |

Where SKUs genuinely diverge, based on the evidence in schemas and docs:

- **Status bodies**: colour-mode body layout, static readback (Kelvin vs RGB, gradual), segment-page cardinality, legacy vs
  modern pages on the same SKU by revision.
- **Write dialects**: the H6181/H6125/H6117/H6053/H6102 "wire_write" families re-encode power, colour and music differently from
  the 0x33 base. Today this is done by **post-hoc byte transforms** (`protocol_transforms.py`) from an H617A frame.
- **Effect bodies**: native DIY formats (H1771 sections, H607C zones, H60A6, H60B0 v3, H7025 0x58, H6179, H6181 palette,
  H1AB2 accumulation) are real semantic differences.
- **Bulk/settings registers** (`h60a_bulk` family) and video/DreamView/projector bodies are product-family specific.
- **Music**: 33 per-SKU variant tables, about 5 selector styles (`common`, `legacy`, `native`, `new`, `mode`) plus parameter-body
  variants.

---

## 3. Model-specific code

### 3a. Modules that exist for particular SKUs or grammars

| Module (LOC) | Handles | Assessment |
|---|---|---|
| `h1771_effects` (180) | Bounded DIY sections | Wire/semantic: own DIY body |
| `h1ab2_effects` (92) | Accumulation codec | Wire/semantic |
| `h607c_effects` (238) | Zoned native DIY | Wire/semantic (zones) |
| `h60a6_effects` (314) | H60A6 effect grammars | Wire/semantic |
| `h60b0_effects` (258), `h60b0_diy` (308) | Ripple/combined effects, revision DIY | Wire/semantic; revision logic inside module |
| `h60b0_controls` (180) | Source controls over H60B0 command grammar | Missing shared boundary: "native source control" also exists for H607C/H60B2/H1771 via traits |
| `h60b2_effects` (75) | Length-delimited palette | Wire/semantic |
| `h6102_capabilities` (301), `h6102_protocol` (38) | Configured identity (Pact picked by user), revision capability resolution | Identity policy, an exception that should be generalised as "configured identity" |
| `h6179_effect_codec` (108), `protocol_h6179` (233) | Custom-command family | Wire: genuinely different command set |
| `h6181_effects` (68) | Palette DIY | Wire |
| `h6199_calibration` (26), `protocol_h6199` (157) | Camera white balance, control/DIY/scene adapters | Wire + product facts |
| `h7025_effects` (186) | 0x58 DIY | Wire |
| `projector*` (≈920) | H6093 optics | Product type: projector is a real separate domain |
| `dreamview` (297) | Grouping over H6099/H607C structures | Shared, but compares `dreamview_grammar == "H607C"` (2 places) |
| `protocol_transforms` (493) | Per-model outbound rewrites (whole-RGB, H6181, H6199 Pact 1, H6125, H6053, H6117, H6102, H60A6 legacy, DreamColor) | Missing boundary: wire dialects encoded as byte rewrites of H617A frames instead of their own Kaitai writer |
| `music_protocol` (271), `music_semantics` (1929) | Per-SKU codebooks and variants | Data: belongs in per-SKU files |
| `native_effect_codecs` (1162) | Selects codecs by `native_effect_codec` | Shared registry: good seam |
| `low_blue_light`, `installation_controls`, `video_applicability`, `native_profile_controls` (1084) | H6072 low blue light; H6099 camera; per-control fw conditions; music/video setting writers | Capability-gated; mostly shared |

### 3b. Grammar and model dispatch in shared code

| Mechanism | Where | Count |
|---|---|---|
| Grammar → generated root tables | `protocol_core` `_STATUS_ROOTS` (52), `_COMMAND_ROOTS` (16), `_STATUS_QUERY_ROOTS` (16), `_COMMAND_ACK_ROOTS` (13), `_MUSIC_WRITE_ROOTS` (13), `_EXTENDED_STATIC_ROOTS`, `_A3_UPLOAD_ROOTS`, `_H6076_ACK_ROOTS`, `_H8604_VIDEO_ROOTS` | ~120 entries |
| Trait checks `*_grammar_has("…")` | coordinator*, protocol_*, effect_* | 93 traits; top: `paired_bar_settings` 18, `bulk_identity` 13, `special_static` 9, `music_selector_bar_parameters` 9 |
| Literal grammar comparisons (`== "H6199"`, `!= "H6179"` …) | protocol_admission (≈25), protocol_effect_bodies, effect_protocol_decoder, effect_diy_codec, projector_protocol, dreamview, coordinator_expectations, h60b0_controls, protocol_settings | ~50 sites |
| Grammar family sets | `VIDEO_GRAMMARS`, `WHOLE_BULB_GRAMMARS`, `MODE_COMMAND_GRAMMARS`, `PERCENT_BRIGHTNESS_STATUS_GRAMMARS`, `_DIY_ACTIVATION_GRAMMARS` in const | 5 sets |
| SKU literal sets | `PACT_WIRE_ROUTE_MODELS`, `MODEL_REVISION_POLICY_REGISTRATIONS`, `effect_catalogue_registry` (187 SKU literals), `effect_contracts` (83), `music_protocol` (67) | - |
| Per-SKU outbound transforms | `outbound_transform`, `static_outbound_transform`, `status_query_transform` fields | 13 profile sites |
| `model=` defaulting to `"H617A"` | `protocol_settings.build_*_query(model="H617A")` | H617A is the implicit base |

Assessment:

- **Genuine differences** (keep as per-SKU codecs): native DIY/effect bodies, projector, video/HDMI settings, bulk/settings
  register sets, music codebooks, status-body layouts by revision.
- **Missing shared boundaries**:
  - *Write dialect*: transforms plus `PACT_WIRE_ROUTE_MODELS` stand in for "this SKU or revision speaks writer X".
  - *Grammar as feature flag*: traits like `paired_bar_settings` and `special_static` are capability facts hidden in grammar
    names. The 58 single-grammar traits are effectively SKU switches.
  - *Grammar name equals SKU name*, so "H617A grammar" on H70C2 reads as a model check (`protocol_identity="H617A"` makes the
    same point).
  - *Status-domain naming drift* (`colormode` vs `colour_mode`, `fw_version` vs `firmware`) blocks one parsed-status type.
  - *Literal grammar comparisons in admission* (`protocol_admission` has ≈25) mix authorisation with dialect.

---

## 4. Govee identity scheme (repository evidence)

| Identity element | Wire source | Code use today |
|---|---|---|
| **SKU** (`Hxxxx`) | BLE local name (`ihoment_`, `Govee_`, `Minger_`, `GBK_`, `GVH_`, `GVH`, `GV`, `Hxxxx_` prefixes: 8 manifest matchers per SKU) | `model_from_ble_name`, `resolve_model`; keys `MODEL_PROFILES` |
| **Pact (type, code)** | Advertisement mfr data `flags, 88 EC, pact_type u2, pact_code u1` (`govee_encryption.advertisement`); encryption marker format 2; AA **0xEF** Pact query reply | `PactIdentityState` (advertised, marker, connection, subscription-bound); `ModelRevisionContext.pact_type/code`; `profile_pact_dependent`; `requires_pact_confirmation`; `_STANDARD_PACTS = {(1,1),(2,1)}` |
| **Firmware / hardware version** | AA 0x06 / AA 0x07 replies (`x.yy.zz`); wireless fw/hw (0x20/0x21 subordinate domains) | `FirmwareVersion.parse`, `profile_identity_fields`, revision policies; `effect_identity_fields`/`scene_identity_fields` |
| **Goods type** | No parser in the repo. Appears only as a label: `goods_type_70_scene` / `h617e_goods_type_70_scene` policies for H617A/C/E/F scene command versions | Name only, keyed by fw ≥ 1.6 and hw ≥ 1.0.2/1.0.3 |
| **Encryption** | Adv flag `0x40`, broadcast version low nibble; V1 AES-ECB/RC4 and V2 AES-GCM sessions | `requires_legacy_encryption` (H60B2 only); adv `supports_encryption` forces encrypted session; `allows_legacy_plaintext_marker` (H6181) |
| **Original controller** | packet-local `ihoment_<SKU>` name + exact fw/hw replies | `original_controller_name_prefix`, `OriginalControllerRevision` (H6138/39/59/81/82) |
| **Configured identity** | User picks Pact in config flow | `ConfiguredIdentityPolicy` (H6102 only) |

Revision partitioning today (input → policy):

| Inputs | Policies |
|---|---|
| Pact only | h612a, h6093, h60b0, h705a, h605c, h8604, standard_pacts (H6046/H6097/H61E5/H7020), h7029, h607c, h61f5, h6179 |
| fw + hw only | h617a, h617c, h617e (goods type 70), h617f, h619a |
| Pact + fw (+hw) | h6053, h6072, h6076, h60a1, h60a6, h618a, h6199, h6117, h6125, h6127, h6102 |
| Pact + fw + hw + original controller | h6139 (H6138/H6139), h6159, h6181, h6182 (hardware ranges such as 1.01.xx and 3.xx.xx pick palette music) |

Observed Pact values include (1,1), (1,2), (1,3), (2,1), (2,2), (3,1), (4,1), (10,1), (10,2) and sentinels such as (6,254)
and (20,254) used as fallbacks for legacy transforms.

Where confusion shows up:

- 60 commits mention Pact (`git log -i --grep=pact`). They cluster in long fix chains for one SKU: H7029 has 6 consecutive
  "Pact admission/authority/geometry" fixes, plus H6199 Pact 1 restore/authorise, H618A Pact 3, H6053 "without Pact reads"
  and H60A6 "Pact 1/2 masked Kelvin".
- 16 issues are titled "*SKU*: owner confirmations by hardware and firmware revision" (#537, #448, #836, #664, #663, #654,
  #634, #567, #640, #607, #603, #558, #571, #580…). Revision qualification is a first-class workflow.
- The name "Pact" covers both a wire field and a capability-authority concept (subscription-bound, advertisement-qualified,
  marker-reconciled). `coordinator.py` has 354 Pact references and `PactIdentityState` has 20 fields.
- Revision status grammars are suffixed ad hoc: `-legacy`, `-intermediate`, `-modern`, `-pact3`, `-Pact1`.
- "goods type" is used as a policy name without any decoded field.
- `protocol_identity="H617A"` on H6022/H617A/C/E/F/H70C2 and `scene_catalogue_sku` aliases add another identity axis.

How identity could structure `models/`, as options rather than a decision:

```
models/<sku>/
  model.yaml            # product facts: geometry, kelvin, sources, catalogue ref, BLE name prefixes
  <sku>.ksy             # imports blocks/*; declares the SKU's domain enums and divergent bodies
  revisions.yaml        # ordered partitions: match {pact: [...], fw: ">=1.6", hw: "1.01.*", original_controller: true}
                        #   -> overrides {status: <sku>.status_v2, writer: blocks/wire_dreamcolor, kelvin: [...], music: ...}
  mapping.yaml          # capability -> kaitai command/field + converter (brightness_percent, register_20_254, ...)
blocks/<area>/*.ksy     # frame20, status_core, segment_page, a3_upload, effect_layer, music_selector, bulk_registers,
                        # wire_dreamcolor (H6125 family), wire_whole_rgb (H6181 family), display (H6099 family) ...
```

- Make the **revision partition** the unit of protocol selection (SKU × {Pact, fw range, hw range, original-controller}).
  Each partition binds one writer dialect, one status schema and one capability set. That replaces today's revision
  policy code, `-legacy` suffixes, `PACT_WIRE_ROUTE_MODELS` and most transforms.
- Name blocks by **dialect/family**, never by SKU (e.g. `wire_dreamcolor` instead of `h6125_wire_write`). Many SKUs share a
  dialect, and some single SKUs span several.
- Keep identity **authority** (when a Pact observation may grant writes) in shared runtime, separate from the declarative
  partition match.

---

## 5. Home Assistant norms for optimistic BLE lights

| Topic | Norm / evidence | Source |
|---|---|---|
| Coordinator choice | `DataUpdateCoordinator` for connection-only devices. `ActiveBluetoothDataUpdateCoordinator` for devices that advertise but sometimes need a connection: `needs_poll_method(service_info, last_poll)` decides and `poll_method` connects. Passive variants are for advertisement-only devices. | https://contributors.home-assistant.io/core/integrations/bluetooth-data/ |
| led_ble (core) | `DataUpdateCoordinator`, `UPDATE_SECONDS = 15`, `DEVICE_TIMEOUT = 30`; passive `async_register_callback` feeds advertisements into the device; `ConfigEntryNotReady` until first update; `stop()` on unload/HA stop | https://github.com/home-assistant/core/blob/dev/homeassistant/components/led_ble/__init__.py, `coordinator.py`, `const.py` |
| led_ble light | No `assumed_state` and no optimistic writes. Commands await the library, and state comes from the device callback (`_handle_coordinator_update` → `async_write_ha_state`). The library confirms via notifications/reads. | https://github.com/home-assistant/core/blob/dev/homeassistant/components/led_ble/light.py |
| switchbot (core) | `ActiveBluetoothDataUpdateCoordinator`: state primarily from advertisements and poll only when `poll_needed` and a connectable device exists. The main light reads device state with no optimistic write. The air-purifier light writes `_attr_is_on` optimistically and uses `RestoreEntity`. | https://github.com/home-assistant/core/blob/dev/homeassistant/components/switchbot/coordinator.py, `light.py` |
| `assumed_state` | "True when the state is a guess, because the device can't report it". The UI shows separate on/off buttons. `should_poll=False` for push. | https://contributors.home-assistant.io/core/entities/entity-class/ |
| Connections | Never start your own scanner. Use `async_ble_device_from_address(..., connectable=True)`, connection timeout ≥10 s, do not reuse `BleakClient` between connections, retry with `bleak-retry-connector`, and add `bluetooth_adapters` to manifest dependencies (already present here). | https://contributors.home-assistant.io/core/integrations/bluetooth/ |
| Adapter selection | "The best signal and available connection slots are considered when making connections". Local adapters hold about 5 (CSR) or 7 (BCM) connections. | https://www.home-assistant.io/connectivity/bluetooth/ |
| ESPHome proxy slots | `active: true` proxies GATT. Default 3 slots on ESP32 (max 9, recommended ≤5, about 1 KB RAM each); RP2040/RP2350 has 3. Continuously connected devices hold a slot; devices that connect briefly free it. `cache_services` speeds reconnects. | https://esphome.io/components/bluetooth_proxy/ |
| ESPHome 2026.8 | Platform-neutral BLE layer; Pico W proxy with 3 slots | https://esphome.io/changelog/2026.8.0.html |
| HA 2026.x releases | No 2026 core release note found that changes Bluetooth slot allocation; the guidance above is current | https://www.home-assistant.io/blog/2026/11/04/release-202611/ (checked) |

This integration today: `DataUpdateCoordinator` with a 30 s `update_interval` only when `profile.state_readable`; advertisement
callbacks for Pact identity; `connection_mode` **release** (default; idle timeouts of 1.5 s for bulbs and 3.0 s otherwise)
vs **hold**; `assumed_state` computed per entity from `control_state_uncertain()` / unreadable power / projector observation;
`iot_class: local_polling`. The coordinator stack (16.2k LOC) layers its own expectation, verification and recovery
machinery on top. That goes well beyond core norms, which are "send, then reflect device-reported state" or "optimistic + restore".

Implications for the rebuild: core light integrations either (a) trust device notifications/reads after each command or
(b) are simply optimistic with `assumed_state`. Neither persists a cross-reconnect recovery baseline. Releasing connections
quickly is the slot-friendly default for proxies with 3 slots. Polling every 30 s while releasing implies a connect every
30 s per readable device, which is costly on proxies. An `ActiveBluetoothDataUpdateCoordinator`-style "poll only when
needed" gate fits release mode better.

---

## Appendix: method and caveats

- Profiles were dumped by importing `const` from a scratch copy with freshly generated Kaitai output, so revision policies were
  not evaluated per Pact/fw combination. Section 4 lists the inputs each policy reads, found by scanning their source.
- Counts of grammar comparisons and SKU literals come from regexes and are approximate (±10%).
- The encryption module embeds vendor-global constants. This survey deliberately does not reproduce them.
