# Regression cases

Use these historical cases to check [compatibility](compatibility.md).  They are not current issue or support status.
The historical rows retain master's terms, including revision, profile and grammar.
Where an internal mechanism has changed, such as the all-models Studio response, check the same
user-visible result through the current design. See [known problems](known-problems.md) for gaps.
Record the relevant case, result and any missing evidence in the review.  A closed issue is not proof of a pass.

This snapshot turns 200 GitHub issues (#115 to #839, open and closed, newest first) into acceptance cases.
Each case says what must be observably true and how to check it.
Issue text is paraphrased. No identifiers, logs or usernames are copied.

Snapshot taken 2026-12-03 from `master` at the 8.0.0-rc line.
"Resolution" lists the closing or cross-referenced PRs (or commits) found through the issue timeline; "no PR" means it was closed without one linked.

## Legend

- **Area**: Discovery (discovery/config flow), Identity (identity/protocol ID/encryption), Controls (power/brightness/colour/Kelvin), Segments, Scenes, Studio (DIY/effects/Studio), Music, Video (video/DreamView), Projector, Connection (connection/recovery, including static-layout recovery around effects), Storage, Frontend, Docs/process, Other.
- **Type**: bug, model (model support), feature, process, research (protocol question settled by evidence).
- **Check**:
  - **U**: unit or common-code test (profiles, Kaitai fixtures, codecs, store logic, frontend unit).
  - **I**: HA integration test with a fake BLE device that replays the profile's evidenced frames.
  - **H**: HA dev instance on owned hardware. Only H617A, H618A and H6199 are owned.
  - **N**: needs an owner of that SKU. Keep the evidence fixtures that stand in for it.
  - **n/a**: pure process or docs.
- Model rows reflect the snapshot.  Check discovery and feedback links against [current support policy](../CONTRIBUTING.md#support-status).

## Acceptance cases

| # | SKU(s) | Area | Type | State | Resolution | Acceptance (observable behaviour) | Check |
|---|---|---|---|---|---|---|---|
| #839 | H6020 | Scenes | model | open | #841 (Experimental) | Discovered from its `Govee_H6020_` name; power, brightness and RGB work; scenes use the evidenced upload route; Sunrise and Fireworks are not offered until BLE-confirmed; status Experimental and linked to #839. | I + N |
| #836 | H1A43 | Docs/process | process | closed (dup) | #837 | n/a: confirmation thread folded into #835. | n/a |
| #835 | H1A43 | Identity | model | open | #837 (Experimental) | Discovered; protocol ID 1/3 with required encryption opens an encrypted session before any control write and is never treated as H1A42 (protocol ID 1/2). | I + N |
| #812 | all (Studio) | Studio | bug | closed | #813 | Live work stays bound to its session, device, sequence and preparation authority: a reconnect never replays a completed write, a foreground control supersedes Live and a stale completion never overwrites a newer owner's status. | U + I + H |
| #802 | H6102 | Identity | model | open | unresolved | Protocol ID 1/1 with firmware 1.08.08 offers RGB and scenes.  Hardware 1.00.03 selects section brightness and the extended colour selector; 1.00.02 retains masked colour.  Owner confirmation is pending. | I + N |
| #795 | H70C2 | Discovery | model | open | #807 (Experimental) | Discovered and set up as H70C2 with its own string-light profile; power, brightness and RGB work; Experimental and linked to #795. | I + N |
| #790 | H607C, H60B0, H6020, H60B2 | Scenes | research | open | #791, #822, #832, #840, #841 | Scene uploads use the subtype evidenced for each model (H607C `0a` bodies sent with subtype `0a`, not the generic prefix); hypotheses stay in `speculative/`; H60B2 music status is recognised during effect recovery. | U + N |
| #788 | H6097, H8604, H66A0 | Music | bug | closed | #789 | Editing an active H6097 music effect makes the new parameters live without reselecting the mode; H8604 apply, verify and recovery never leave partial state or hide contradicting readback. | I + N |
| #778 | H617C | Controls | bug | closed | #785 | While the device reports a DIY or unnamed effect, the light publishes no `rgb_color`; a startup default is never shown as observed colour. | I + H (H617A profile) |
| #777 | H7029 | Identity | model | open (Supported) | #792, #811, #820, #831 | Unencrypted controls are allowed when the advertised protocol ID says so; per-bulb segments work; Supported. | I + N |
| #776 | H6076 | Connection | bug (regression) | closed | #779 | After a complete static colour and brightness, selecting a native effect succeeds; completed RGB recovery intent is kept, not discarded. | I + N |
| #769 | H1A42 | Scenes | bug | closed | #771 | Scene codes 42 and 43 (White Light, Illumination) are not offered on H1A42. | U |
| #767 | H6159, H6139, H6182, H61E5, H1AB2 | Scenes | bug | closed | #768 | An edited saved palette scene is activated through its authored upload route, not the native selector; H61E5 BLE geometry stays at 12 positions until more evidence. | U + I |
| #765 | all | Connection | bug | closed | #766 | Stale-GATT recovery uses a client that can clear the service cache; connection failures carry HA's Bluetooth reachability explanation in logs and diagnostics. | U + I |
| #752 | H6138 | Discovery | model | closed | #772, #781 | Own H6138 profile, set up from the printed SKU; Supported. | I + N |
| #747 | all (Studio) | Frontend | feature | closed | #748 | Studio starts and stays usable on Safari 15.6 (no class static blocks; CSS fallbacks for colour functions and container queries). | U (bundle smoke) |
| #745 | H617A, H618A | Connection | bug | closed | #744 | After a reload while a native effect runs, choosing another effect or Off succeeds using the retained static colours and brightness that can be read independently. | I + H |
| #740 | H6199 | Studio | bug | closed | #741 | Turning Live off after a preview restores the static appearance from before the preview. | I + H |
| #732 | none | Docs/process | process | closed | #736 | n/a: tests run on HA 2026.11 with `pytest-homeassistant`. | n/a (CI) |
| #731 | H61E5 | Controls | model | open | #735, #821 | Own H61E5 profile (not borrowed H61F5) with its own Kelvin scope and static recovery. | I + N |
| #712 | H6199 | Video | bug (perf) | closed | #714, #718, #725, #726 | Switching Movie and Game sends only the needed BLE exchanges; repeat reads of unchanged policy are avoided and verification is deferred. | I (count frames) + H |
| #709 | H6199 (Studio) | Storage | bug (perf) | closed | #714 | Updating one Apply record does not copy or recheck unrelated records; storage limits are kept. | U |
| #708 | H617A | Studio | bug | closed | #719 | A Live preview superseded during preparation is restored when Live is cancelled; the device never stays on an unselected preview. | I + H |
| #705 | H6139 | Connection | model | open | #711, #717 | Own profile; switching effects keeps retained recovery state. | I + N |
| #690 | H618A | Discovery | model | closed | #693, #724, #729 | Own H618A profile; effects restore on protocol ID 3 hardware; Supported. | I + H |
| #688 | H8604 | Video | model | open | #694, #696, #773, #786, #824 | Video controls, HDMI blank-screen policy, valid softness and readback; declared effect workflows admitted; Experimental. | I + N |
| #687 | H612A | Segments | model | closed | #692, #695, #774, #784, #816 | Geometry qualified before mask writes; scene geometry correct; Supported. | I + N |
| #684 | H6199 | Studio | bug | closed | #701 | A palette upload is not reported `applied` unless activation is confirmed; after a BLE timeout the original static appearance can be recovered. | I + H |
| #664 | H1AB2 | Docs/process | process | closed (not planned) | n/a | n/a: folded into #621. | n/a |
| #663 | H6093 | Docs/process | process | closed (not planned) | n/a | n/a: folded into #623. | n/a |
| #662 | H6053 | Connection | model | open | #676, #699, #723, #794, #808, #829, #834 | Paired bars are separate sources; controls qualify without protocol ID reads; effects activate after silent uploads, with paced uploads, stale-GATT recovery and the static bank restored; independent bar brightness is refused before any write on the evidenced revision. | I + N |
| #654 | H6182 | Docs/process | process | closed | see #651 | n/a: confirmation thread. | n/a |
| #652 | all (Studio) | Frontend | bug | closed | #653 | Diagnostics longer than 128 characters do not stop Studio updates. | U (frontend unit) |
| #651 | H6182 | Identity | model | closed | #655, #657, #660, #661, #679 | Legacy H6182 controls stay available without firmware readback; OTA data is never read as an encryption marker; static colours are restored; Supported. | U + I + N |
| #640 | H6159 | Docs/process | process | closed (not planned) | n/a | n/a: folded into #636. | n/a |
| #637 | all (Studio) | Other | bug | closed | #638 | Every Studio rejection, including validation before BLE, is logged at debug with SKU and reason. | U |
| #636 | H6159 | Identity | model | closed | #643, #644, #713 | Own profile (not H6127/H6125); colour controls survive missing identity; no lockout after turning off. | I + N |
| #634 | H6127 | Identity | process | closed | #635, #638, #722, #734 | Setup finishes when identity replies arrive split across notifications. | I |
| #630 | H6127 | Discovery | model | closed | #635 | Own H6127 profile from the `ihoment_H6127` name; Supported. | I + N |
| #628 | H60B0 | Studio | feature | closed | no linked PR (see #656) | Studio can capture the current static layout as a preset and create new presets from scratch. | I |
| #624 | all | Controls | bug | closed | #625 | Every Kelvin-capable SKU declares its own range per revision; requests are clamped to that range; valid native readback outside it is kept. | U (profile invariant) |
| #623 | H6093 | Projector | model | open | #666, #667, #675, #689, #815 | Native projector profile: power, aurora/stars, colours, patterns and scenes through the projector route; sounds and controls survive interruptions and BLE releases. | I + N |
| #622 | H6022 | Scenes | model | open | #707, #819 | Own profile; scenes restore after colour temperature. | I + N |
| #621 | H1AB2 | Controls | model | closed | #665, #674, #678 | Native profile with 1000–10000 K; effects restore after segment edits; Supported. | I + N |
| #607 | H705A | Docs/process | process | closed (not planned) | n/a | n/a: folded into #596. | n/a |
| #603 | H60B2 | Docs/process | process | closed | see #600 | n/a: confirmation thread. | n/a |
| #600 | H60B2 | Segments | model | closed | #605, #608, #609 | Whole-lamp and per-head RGB with correct head names; missing hardware reply tolerated; Supported. | I + N |
| #596 | H705A | Discovery | model | open | #612 | Own H705A profile (not H7025); Experimental. | I + N |
| #590 | H617A | Connection | bug (env) | closed | no change (adapter fault) | An unreachable device makes setup retry with a logged reason; HA bootstrap is not blocked indefinitely. | I |
| #588 | all | Other | bug (perf) | closed | #589 | An idle poll with unchanged state does not rebuild the effect list. | U |
| #587 | H1A42, H61F5, H66A0 | Connection | bug | closed | #592 | A failed encrypted handshake on a background poll is handled like any BLE failure: the light stays available, with no traceback. | I |
| #580 | H6181 | Docs/process | process | closed | see #579 | n/a: confirmation thread. | n/a |
| #579 | H6181 | Identity | model | closed | #581, #593, #594, #595, #641 | Setup succeeds; legacy Kelvin readback recognised; colour controls after connect; music sensitivity and palette modes read; Supported. | I + N |
| #577 | none | Docs/process | process | closed | maintainer policy | n/a: release cadence. | n/a |
| #571 | H605C | Docs/process | process | closed | see #563 | n/a: confirmation thread. | n/a |
| #570 | H6117 | Studio | feature | closed | #656 | Studio saves and recalls a native static RGB segment composition. | I + H |
| #569 | H6117 | Identity | bug | closed | #573 | After missed identity replies, controls recover; temporary readiness is never reported as "does not support". | I |
| #568 | all (Studio) | Studio | feature | closed | #669 | A saved design can be applied to several compatible lights in one Studio action. | I |
| #567 | H619A | Docs/process | process | closed | see #564 | n/a: confirmation thread. | n/a |
| #566 | H60B0 | Docs/process | process | closed | see #565 | n/a: confirmation thread. | n/a |
| #565 | H60B0 | Connection | model | closed | #574, #610, #614, #629, #632 | Combined controls; source colour temperature restored after reload; full layout preserved when stopping effects; Supported. | I + N |
| #564 | H619A | Segments | model | closed | #572, #737, #830 | Segment readback recovers across revisions; Supported. | I + N |
| #563 | H605C | Video | model | closed | #575, #648 | Own H605C profile with video controls; Supported. | I + N |
| #560 | H1A42, H61F5 | Segments | feature | closed | #561 | Segment controls follow the installed IC count (`aa 40`), including cut H1A42 and cut or extended H61F5. | U + I |
| #558 | H1771 | Docs/process | process | closed | see #551 | n/a: confirmation thread. | n/a |
| #551 | H1771 | Controls | model | closed | #559, #615, #650, #659 | Front light and wall wash are separate, independently powered entities; effects restore from the current layout; Supported. | I + N |
| #549 | H617C (all) | Connection | bug | open (pending upstream) | #556 (merged) | Every dropped or abandoned BLE client is disconnected and released; repeated failures do not leak D-Bus connections. | I (disconnect accounting) + N |
| #548 | H61F5 | Segments | bug | closed | #557 | An advertisement never resets a cut strip's segment count; whole-strip Kelvin confirms on the observed segments. | I |
| #537 | H6117 | Docs/process | process | open | #538, #544, #573, #806 | n/a: confirmation thread (fixes listed under #536 and #569). | n/a |
| #536 | H6117 | Connection | model | closed | #538, #544, #806 | Own profile; fast and delayed replies kept; static levels preserved across effects; Experimental. | I + N |
| #532 | H6199 | Video | bug | closed | #534 | Video-effect settings and DreamView stored settings are tracked and named separately; blank effect fields do not inherit the last state. | I + H |
| #518 | H607C | Identity | bug | closed | #519, #616 | A valid identity from the connection marker or current-subscription advert unlocks RGB, Kelvin and Gradual on a healthy connection. | I |
| #514 | H6199 | Video | bug | closed | #515 | Camera status stays healthy between reports and does not flip to unknown. | I + H |
| #511 | H607C | Docs/process | process | closed | see #507, #518 | n/a: confirmation thread. | n/a |
| #507 | H607C | Discovery | model | closed | #513 | Own H607C profile; Supported. | I + N |
| #494 | H600A | Docs/process | process | closed | #499 | n/a: confirmation thread. | n/a |
| #492 | H600A | Discovery | model | closed | #495 | Bulb discovered from `ihoment_H600A_`; Supported. | I + N |
| #490 | all (Studio) | Frontend | feature | closed | v7.29.0 option | A per-entry "Register Effect Studio panel" option; the panel is removed once every enabled entry opts out. | I |
| #486 | H6072 | Controls | model | closed | #487, #547 | Revision-aware H6072 floor-lamp profile; Supported. | I + N |
| #481 | H6046 | Docs/process | process | closed | #489 | n/a: confirmation thread. | n/a |
| #479 | H6046 | Discovery | model | closed | #482 | Light bar discovered from `Govee_H6046_`; Supported. | I + N |
| #476 | H6076 | Controls | bug | closed | #475 | On FW 1.04.05, a Kelvin change is confirmed from segment readback and no longer fails as "device command failed". | I + N |
| #466 | H6097 | Video | bug | closed | #462 | After a native Movie or Game is applied, the effect selector shows the native name; a saved copy shows only when it was chosen. | I |
| #464 | none | Docs/process | process | closed | #467 | n/a: catalogue size (the content must still load identically). | n/a |
| #463 | none | Docs/process | process | closed | #468, #477 | n/a: coordinator split. | n/a |
| #461 | H6097 | Video | bug | closed | #462 | Same as #466; owner report. | I |
| #457 | none | Other | bug (env) | closed | no change (HACS) | n/a: install problem outside the integration (see #209 for packaging). | n/a |
| #451 | H7025 | Connection | model | closed | #697, #715, #716, #728 | Static state restored before effects; whole-strip RGB proof kept across a clean planned release; native DIY; Supported. | I + N |
| #450 | H66A0 | Docs/process | process | closed | #459, #789 | n/a: confirmation thread. | n/a |
| #449 | H61F5 | Docs/process | process | closed | #459 | n/a: confirmation thread. | n/a |
| #448 | H6179 | Controls | model | open | #483, #485 | Setup and RGB state restored; Kelvin and revision-specific controls correct; Experimental. | I + N |
| #447 | H6125 | Docs/process | process | closed | #459 | n/a: confirmation thread. | n/a |
| #446 | H6099 | Docs/process | process | closed | #459 | n/a: confirmation thread. | n/a |
| #445 | H6097 | Docs/process | process | closed | #462 | n/a: confirmation thread. | n/a |
| #444 | H1A42 | Docs/process | process | closed | #459 | n/a: confirmation thread. | n/a |
| #443 | H617A | Docs/process | process | closed | #459 | n/a: confirmation thread. | n/a |
| #442 | multiple | Docs/process | process | closed | #456, #459 | n/a: retired tracker. | n/a |
| #441 | all (Studio) | Storage | bug | closed | #454 | The full device catalogue reaches Studio within the WebSocket byte limit (262,144 bytes). | U |
| #438 | H6199 | Video | bug | closed | #452 | DreamView group controls are exposed and their service calls succeed. | I + H |
| #431 | H6097 | Video | model | closed | #437 | TV backlight discovered; video and Kelvin work; Supported. | I + N |
| #430 | H6199, H66A0 | Video | process | closed | #436 | DreamView sample fields are named All/Part and Game/Movie, with migration from the old service. | U |
| #429 | H66A0, H1A42 | Segments | bug | closed | #465 | Segment Kelvin is confirmed from segment pages read after the light settles, not from an `aa 05` echo. | I + N |
| #427 | H6099 (Studio) | Storage | bug | closed | fixed in v7.21.0 | The Studio catalogue stays within the JSON value cap; Studio loads. | U |
| #424 | H6102 | Music | model | closed | #428 | H6102 protocol ID 1/1 exposes scenes and music modes from owner-verified frames. | U + N |
| #418 | H66A0 (all) | Identity | bug | closed | #426 | A late identity reply that nothing waits for does not abort the setup refresh; setup completes. | I |
| #416 | H617A | Connection | bug | closed | env fix (#459 ref) | A peer-terminated connection during setup leads to a retry, not a stuck `setup_in_progress`. | I + H |
| #415 | all (Studio) | Frontend | bug | closed | #419 | The colour picker stays open in the iOS Companion app. | U (WebKit) |
| #413 | H617C | Connection | bug | closed | #423 | H617C connects and has Studio, 30-IC music, gradual and readback. | I + N |
| #411 | all (Studio) | Frontend | feature | closed | #456 | The Experimental notice links to the model's feedback issue with diagnostics guidance. | U |
| #409 | none | Docs/process | process | closed | #410 | n/a | n/a |
| #408 | H66A0 | Video | feature | closed | b926af7 | H66A0 DreamView uses the shared DreamView grammar with no `!= H6099` gates. | U + N |
| #406 | none | Docs/process | process | closed | #407 | n/a | n/a |
| #404 | all | Docs/process | process | closed | #405 | n/a: each SKU has one status (Supported/Experimental). | n/a |
| #403 | H601C | Scenes | bug | closed | #412 | The exact-SKU catalogue (66 scenes) is selectable from the light and from Studio. | U + I |
| #402 | H60A1, H60A6 | Scenes | feature | closed | #421 | Native scenes and DIY; the H60A6 ring has no separate brightness and the primary light uses the shared master level. | I + N |
| #401 | H6076 | Segments | feature | closed | #414 | Segment colour controls with readback, native scenes and DIY. | I + N |
| #400 | H6099, H60A1, H60A6, H6102, H7025 | Discovery | bug | closed | #420 | Adverts trigger discovery (including `GVH60A1`-style names with no underscore); an entry set up under another model migrates. | U (matchers) + I |
| #398 | none | Docs/process | process | closed | #399 | n/a | n/a |
| #395 | none | Docs/process | process | closed | #396 | n/a | n/a |
| #393 | none | Docs/process | process | closed | #394 | n/a | n/a |
| #392 | H61F5 | Identity | model | closed | 12ad1a6 | v1-encrypted session; controls work; Supported. | U (crypto vectors) + I + N |
| #391 | H1A42 | Identity | model | closed | b8e02bc, #771 | v2 (AES-GCM) encryption, protocol ID 1/2, 5 segments; Supported. | U + I + N |
| #390 | H66A0 | Video | model | closed | c85a0cb | TV Backlight 3 Pro: video and 16 music modes; Supported. | I + N |
| #389 | multiple | Segments | research | closed | no PR | Product IC count from the app table stays separate from the installed `aa 40` count; video features gated on subordinate versions where evidenced. | U |
| #382 | H6125 | Discovery | bug (regression) | closed | #380, #386 | An entry set up under the wrong model migrates to the detected SKU; H6125 controller revisions work. | I |
| #381 | none | Docs/process | process (security) | closed | 49ffcf7 | n/a | n/a |
| #376 | H6099 | Video | feature | closed (not planned) | none | n/a: camera image access is out of scope. | n/a |
| #373 | H6199 | Video | bug | closed | #374 | Capabilities and camera status do not change during idle polls or across reconnects. | I + H |
| #347 | H617E | Connection | bug | closed | later releases | H617E sets up and controls work (no "unreachable at setup"). | I + N |
| #343 | H6076 | Music | model | closed | #367 | H6076 music modes encoded per decrypted capture. | U + N |
| #340 | H60A1 | Discovery | model | closed | #341 | Ceiling light set up from a `GVH60A1` name; Supported. | I + N |
| #339 | H60A6 | Controls | model | closed | #341, #356 | Ceiling light with Kelvin; Supported. | I + N |
| #329 | H601C | Discovery | model | closed | #341 | Pre-Matter downlight supported over BLE. | I + N |
| #310 | H6102 | Identity | bug | closed | #365 | A legacy H6102 with no encryption sets up (no `encryption_selection_failed`) and the brightness register is right. | I + N |
| #306 | multiple | Video | bug (arch) | closed | 2944e45 | DreamView operations depend only on DreamView capability, not unrelated grammars or capacity. | U |
| #304 | all | Identity | bug | closed | #305 | A device-info reply with encryption version 0 sets up a plaintext session. | U + I |
| #303 | multiple | Controls | bug | closed | no PR | Colour-mode replies with a nonzero big-endian Kelvin parse; setup succeeds and Kelvin is observed. | U + I |
| #297 | multiple | Video | bug (arch) | closed | #298 | Video mode values specific to a grammar survive effect selection. | U |
| #294 | H6199 | Video | bug | closed | #295 | H6199 protocol coverage, observed-state keeping and consistent capabilities. | I + H |
| #293 | H6199 | Connection | bug | closed | #545, #361 | Older H6199 (HW 1.00.01) sets up when brightness or mode replies are missing; legacy protocol ID 1 RGB and brightness work. | I + N |
| #290 | H6199 (all) | Music | bug | closed | #291 | A music-profile apply that fails before any write leaves retained music settings untouched. | I |
| #288 | all | Controls | bug | closed | #289 | Rollback, failed video deployment and blank-screen paths never publish state that was not sent; fresh segment observations win. | I |
| #286 | all | Studio | bug (arch) | closed | #287 | Qualified devices use shared workflows without another product's limits, music parameters or colour-state assumptions. | U + I |
| #285 | all | Studio | bug (arch) | closed | #287 | Effect activation and confirmation are chosen by declared grammar, not SKU identity. | U |
| #278 | all | Identity | bug (arch) | closed | #279 | Command and status grammars are declared and parsed independently. | U |
| #275 | all | Connection | bug (arch) | closed | no PR | Every outbound frame (queries, controls, previews, uploads) goes through one transmit path with shared pacing, encryption and logging. | U |
| #272 | all | Other | feature (arch) | closed | #273 | Support facts live in profiles, Kaitai and shared operations, not scattered assumptions. | U |
| #271 | multiple | Video | feature (arch) | closed | #274 | Video workflows are reusable across DreamView models. | U |
| #268 | all | Other | bug | closed | cc2f43f | No deprecated device-registry lookup; HA logs no deprecation warning. | I |
| #258 | H6099 | Discovery | model | closed | #295 | H6099 sets up and colour works. | I + N |
| #257 | multiple | Identity | feature | closed | #298 and later | v1 and v2 encrypted BLE sessions work end to end. | U (vectors) + I |
| #247 | H6076 | Connection | bug (regression) | closed | #254, #475 | H6076 connects after an upgrade without recreating the entry. | I + N |
| #227 | H6179 | Controls | bug | closed | #259 | Choosing a colour changes the H6179's colour. | I + N |
| #210 | H6199 | Other | feature | closed (not planned) | none | n/a: no Wi-Fi provisioning. | n/a |
| #209 | none | Docs/process | process | closed | 7127598 | n/a: HACS installs the release zip, which includes generated files. | n/a (CI) |
| #204 | none | Docs/process | process (security) | closed | b05ee6f | n/a | n/a |
| #203 | none | Docs/process | process (security) | closed | b05ee6f | n/a | n/a |
| #202 | none | Docs/process | process | closed | b05ee6f | n/a: the coverage gate uses the exact value. | n/a (CI) |
| #201 | none | Docs/process | process | closed | b05ee6f | n/a: release uses the validated commit SHA. | n/a (CI) |
| #192 | all (Studio) | Studio | bug | closed | ux branch, v6.5.0-rc.2 | A failed scene-speed confirmation maps to `apply_failed`. | U |
| #191 | all (Studio) | Studio | bug | closed | ux branch | A missing effect returns `not_found`; a malformed ID returns `invalid_format`; only a real incompatibility returns `unsupported_model`. | U |
| #190 | all (Studio) | Frontend | bug | closed | ux branch | An unloaded or absent device shows as unavailable, not as an unsupported effect. | U |
| #189 | all (Studio) | Frontend | bug | closed | ux branch | An empty scene variant string is accepted. | U |
| #188 | all (Studio) | Storage | bug | closed | ux branch | Autosave takes the returned revision when content changes in flight; no false conflict. | U |
| #187 | all (Studio) | Storage | bug | closed | ux branch | Library summaries never expose opaque content as a `template`. | U |
| #186 | all (Studio) | Frontend | bug | closed | ux branch | A non-object editor manifest falls back to the stable editor and does not fail setup. | U |
| #185 | all (Studio) | Frontend | bug | closed | ux branch | After a two-tab draft conflict, the stale tab forks its edits instead of losing or overwriting them. | U |
| #184 | all (Studio) | Frontend | bug | closed | ux branch | Failed or stale subscriptions are removed; payloads are validated; older snapshots never roll state back. | U |
| #183 | all (Studio) | Storage | bug | closed | ux branch | Apply responses and deployment subscriptions leave out unsaved snapshot content. | U |
| #182 | all (Studio) | Storage | bug | closed | ux branch | Persisted and WebSocket data is bounded; one malformed record is repaired or skipped without disabling the store. | U |
| #181 | all (Studio) | Storage | bug | closed | ux branch | A store written by a newer minor version is refused, not overwritten. | U |
| #180 | all (Studio) | Frontend | bug | closed | ux branch | Non-admins are not subscribed to deployments and get the read-only library. | U + I |
| #179 | all (Studio) | Frontend | bug | closed | ux branch | A save that completes after navigation never overwrites another effect's state or draft. | U |
| #177 | all (Studio) | Frontend | bug | closed | ux branch | Unknown raw layered selection or order values and empty imports do not crash previews. | U |
| #176 | H617A | Scenes | bug | closed | #178 | A layered scene with no `raw_param` defaults to empty bytes. | U |
| #170 | all (Studio) | Frontend | bug | closed | ux branch | A failed draft flush keeps the user in the editor with a warning and a retry. | U |
| #169 | all (Studio) | Frontend | bug | closed | ux branch | Editor transitions are serialised; no orphan drafts. | U |
| #168 | all (Studio) | Frontend | bug | closed | ux branch | Stale catalogue and detail responses are discarded after the selection changes. | U |
| #167 | all (Studio) | Frontend | bug | closed | ux branch | Opaque content has an explicit DTO that does not claim known kinds. | U (typecheck) |
| #166 | H617A | Scenes | research | closed | evidence | Packed area `0x00` and `0xA0` both mean full width and round-trip byte-for-byte. | U |
| #165 | H617A | Scenes | feature | closed | #175 | Type-2 scene details decode to canonical layered content in record order. | U |
| #164 | H617A | Scenes | bug | closed | #174 | Every committed H617A type-2 body parses; wire fidelity is separate from authoring limits. | U |
| #163 | all (Studio) | Studio | bug | closed | ux branch | Deployment snapshots are for administrators only. | I |
| #162 | H617A | Docs/process | process | closed | #171 | n/a: capability atlas correction. | n/a |
| #155 | H617A | Studio | bug | closed | #156 | A type04 DIY upload is followed by its evidenced 16-bit selector and activates. | U + H |
| #153 | all (Studio) | Frontend | bug | closed | #154 | Device `configuration_url` is set explicitly so a rollback clears the editor link. | I |
| #150 | H617A | Studio | bug | closed | #151 | DIY readback keeps the full 16-bit code. | U |
| #148 | H7025 | Music | research | closed | #385 | Per-style music tails match the cross-checked `music_body.ksy`. | U |
| #138 | none | Other | feature | closed (not planned) | none | n/a: HA platform limit. | n/a |
| #136 | H6199 | Video | feature | closed | research only | n/a: no in-HA camera calibration. | n/a |
| #132 | H6199 | Controls | bug | closed | #145 | `set_white_brightness` confirms on H6199 without spurious errors. | H |
| #131 | H617A | Other | research | closed | evidence | Register `0xa3` (gradual flag) is preserved, not exposed on H617A. | U |
| #130 | multiple | Music | research | closed | evidence | The Fountain speed byte is preserved as observed. | U |
| #129 | multiple | Music | research | closed (not planned) | none | n/a | n/a |
| #128 | H617A | Studio | research | closed | #151 | Same as #150. | U |
| #127 | multiple | Segments | research | closed | evidence | `aa 40` IC count is parsed as evidenced (16-bit). | U |
| #126 | multiple | Other | research | closed | evidence | The clock frame offset byte matches the evidence. | U |
| #125 | H617A | Scenes | research | closed | evidence | Layout-1 type-1 bodies are not offered for H617A. | U |
| #117 | H6125 | Discovery | model | closed | #380 | H6125 has its own profile with controller revisions; Supported. | I + N |
| #115 | H6102 | Discovery | model | closed | #137, #260 | H6102 is identified as H6102, not H617A, and has revision-aware scenes. | U + I |

## Projector appearance after scene activation

A native scene can replace both projector sources.  Its activation acknowledgement does not confirm their appearance.
In [the projector fixture](../tests/models/test_projector.py), edit a source, withhold appearance readback and activate a native scene.
The previous source settings must no longer be reported.

## High-risk regressions

These are ranked by how many users a regression could affect and how hard it is to see without owner hardware.
In addition, check discovery matchers (#400, #340, #835, #621–#623): every registered SKU needs a manifest match,
including irregular names such as `GVH60A1…` with no underscore and names with the `ihoment_` prefix.

| Rank | Issues | Why it is at risk | Minimum guard |
|---:|---|---|---|
| 1 | #745, #776, #715/#716, #674, #632, #806, #819, #821 | Capture the previous static appearance and use independently readable retained values across attach, reload, effect exit, Cancel and failures. Do not refuse restoration when those values suffice. | I: per-identity matrix (attach to a running effect, then effect or Off; reload, then effect) + H on H617A/H618A |
| 2 | #418, #569, #634/#722, #518, #636/#644, #651/#657/#660, #293 | Late, split or missing identity replies mean not ready, not unsupported. Do not mistake unrelated update bytes for encryption markers; keep safe setup controls. | I: fake device that delays, splits, drops and reorders identity replies |
| 3 | #304, #310, #777/#820, #587, #392, #391, #835 | Encryption selection: plaintext version 0, legacy protocol ID, v1/v2, and handshake failure on a poll. | U crypto vectors + I per encryption mode |
| 4 | #382, #115, #400, #596, #731 | Migrate entries assigned to the wrong model. Each SKU declares its own facts; shared behaviour follows capabilities and layouts, not the SKU name. | I: config-entry migration tests with a mismatched advertised SKU |
| 5 | #624, #476, #429, #548, #303 | Kelvin ranges and clamping differ. Confirm segment Kelvin from segment pages after settling, not an `aa 05` echo. | U: each Kelvin model declares its range; I: confirmation replay |
| 6 | #549, #765 | Always release clients. Retry setup rather than hanging, and tolerate temporary poll failures. | I: assert disconnect and close on every failure path; the stale-GATT path uses the cache-capable client |
| 7 | #560, #548, #687/#695, #564/#737 | Use the installed `aa 40` count before building a segment mask. Advertisements must not reset it. | I: cut-strip and extended-strip fixtures |
| 8 | #778, #288, #290, #684 | Requested values are not observations. Do not report `applied` without activation evidence or publish values that were never sent. | I: no attribute without an observation; failed zero-write paths leave state unchanged |
| 9 | #812, #708, #740 | Bind Live work to its session and request sequence. Discard stale completions. | U race suite + H on H617A/H6199 |
| 10 | #441, #427, #588, #709, #712 | Keep WebSocket payloads and stores bounded and avoid unnecessary work as catalogues grow. | U: catalogue payload size budget; I: frame counts per Video apply |
| 11 | #769, #403, #767, #790 | Offer scenes the light accepts and choose a route it supports. | U: cross-check the catalogue against the model (refused codes excluded, route chosen by message layout) |
| 12 | #438, #532, #466, #373, #514 | H6199 video and DreamView state and naming. | I + H on H6199 |

The owned hardware (H617A, H618A, H6199) covers ranks 1, 2 (partly), 9 and 12.
Retain replay fixtures from Kaitai and issue evidence for SKUs without hardware access.
