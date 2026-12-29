# Upgrade compatibility

Use the last published release to establish user expectations, not device behaviour.  Compare the target branch
separately.  Apply [model policy](../CONTRIBUTING.md#adding-a-model) and verify [device evidence](evidence.md)
before explaining any historical difference.  Keep compatibility handling out of model declarations.
Preserve what users can do, not every historical spelling.  When correcting a name, document the replacement
and any required automation change.  Prefer a general, unambiguous matching rule over per-model aliases.

## Open upgrade gaps

### Before you upgrade to 10.0.0 or a release candidate

The minimum Home Assistant version rises from 2026.9 to 2026.11.
Take a full Home Assistant backup and keep it somewhere accessible before updating.
Record the settings of important effects and unfinished drafts while you can still open them.
Check the breaking changes below before relying on scheduled automations.

### What carries over

Config entries created by v7.41.0 or an earlier release candidate carry over.  Keep those entries and their registry rows.
Entries older than those require fresh setup.
Compatible options, saved effects, preferences and scene defaults load automatically in place.
On startup the integration tries to convert older music and video profiles, saved mode defaults,
and generic Paint, single, combined palette and Advanced effects.  Check segment counts
before applying them.  Upgrading never uploads an effect to a light.
Studio assigns numbers separately for each light.  Previous numbers do not establish which designs are on the light.
You do not need to renumber saved designs.  When you next apply one, Studio automatically assigns a number
if needed and uploads the design, replacing any content already at that number.
`diy_destination` in `apply_custom_effect`
still overrides it, and `overwrite_confirmed` is accepted but changes nothing.
It keeps a private backup before replacing each document.  If a profile cannot be safely converted,
the affected document stays unchanged.  Named modes may then use catalogue settings instead of your custom settings.
This is best effort, not a conversion of every older format.  Check your effects in Studio after restarting.
Do not rely on old drafts, active workspaces, deployment history or DreamView claims being imported.
Existing migration backups are not imported or deleted.  Cached device data is not proof of the current lamp state.
An unsupported store version leaves the affected feature unavailable without rewriting the store.
If Studio cannot load, check **Settings > System > Repairs** and the logs.
Recreate unsupported effects in Studio when available.  Do not edit storage files.
To roll back, restore the full pre-upgrade backup rather than installing older code over newer data.

### Breaking changes

Music effects now carry the names the app shows.  Update automations that select one by name (`light.turn_on` `effect`):
- Energetic is now Energic, except on H6042, H6046 and H6053, where it is Vivid.
- Day And Night is now Day and Night.
- H1A42, H1A43, H1AB2 and H61F5: Meteor is now Luminous and Ripple is now UFO.
- H1771: Expansion is now Flexing, Flowing is now Luminous, Pulse is now Hopping and Piano is now Piano Keys.
- H6020 and H70B1: Meteor Shower is now Meteor shower.
- H6022: Meteor is now Meteor shower, Rolling is now Light Waves, Separation is now Color Painting and Fountain is now Dandelion.
- H6042, H6046 and H6053: Glitter is now Shiny and Rainbow Ring is now Rainbow Circle.  H6042: Jumping Ball is now Bouncing Ball.
- H6046 and H6053: Impact is now Strike and Spray is now Vibrate.
- H6072 and H6076: Beat is now Strike, Spray is now Vibrate and Shiny is now Luminous.
- H607C Paired and H60B0 Combined are now Custom.
- H60B2: Colourful is now Colorful.
- H66A0: Painting is now Color Painting.
- H705A and H705F: Firefly is now Luminous and Jumping is now Heart Beating.
- H70B1: Colour Flip is now Color Flip, Cross Star is now Crossing and Dream Colour is now Dream color.

Studio's palette effects and styles also carry the app's names, such as Twinkle (was Blinking), Chasing (was Stream), Rainbow (was Flow) and Crossing (was Chase).  Saved effects are unchanged.

Every lamp needs a listed protocol ID in its advertisement or scan response, unless its Bluetooth name chooses the
controller (H6102, H6117, H6125, H6127, H6138, H6139, H6159, H6181 and H6182).
Lamps advertising no ID or an unlisted one, such as the recorded H60A6 on 2/1, no longer set up.
Existing entries keep their settings but stay unavailable until the lamp advertises a listed ID.
H613B, H613C, H613D and H613E require a complete Bluetooth advertisement with controller ID 10/1, 10/2 or 65535/255.
If an existing strip is unavailable, check that the adapter or proxy receives the manufacturer data, not just the name.

A lamp reporting a version that is not a number now finishes setup, reading it as 0.
H61E5, H61F5, H1A42, H1A43, H1AB2, H612A and H7046 keep their known light count when they report 0x1000 or more; other lamps read the count as reported.
An upload's acknowledgement may arrive up to 3 s for every four packets after the first packet is written.
A segment read accepts whichever page the lamp returns.
A lamp following a day-sync schedule no longer raises an unexpected-message notice.

Search scripts and automations for these removed `ha_govee_led_ble` actions:

- **H6099:** Replace `set_installation_direction` and `read_installation_controls` with the
  **Strip direction** select and **Camera status** sensor.  Use the options shown on the device
  rather than copying the old numeric direction into an automation.
- **DreamView:** Remove `replace_dreamview_group`, `delete_dreamview_group`, `read_dreamview_group`
  and `set_dreamview_sample`.  The integration [controls existing groups](known-problems.md) only.
  Check for member entries disabled by the previous version before expecting independent control.
- **H1AB2 on an earlier release candidate:** Remove `calibrate_strip`.  Home Assistant can read the installed
  length but cannot set it.

Studio no longer saves edits automatically.  Use Save to keep a draft and Apply to change the light.
Turning Live off leaves the light and draft unchanged.
Movie and Game share current Video settings instead of loading separate defaults on a source switch.
A partial video change while another mode runs now starts from the last shown or first-use video settings instead of being refused.
H66A0 starts a partial video change from another mode with the last video settings it showed.
Use a saved profile to recall specific settings.

The [v7.41.0 device table](https://github.com/teh-hippo/ha-govee-led-ble/blob/v7.41.0/README.md#device-support)
lists 29 models.  All are registered.

H7025 reads its state in one combined request, as the app does.  A new setting chooses one or two strings of 15 bulbs, and colour and section controls follow the count the lamp reports.
All 114 scene ID pairs remain, including Rainbow (15683, 25512).  For duplicate labels, select Christmas-A/B,
Halloween-A/B/C/D, Party-A/B or Meditation [Life]/[Emotion].
Star Flash requires a saved secondary colour.  If an older document omitted it, recreate the effect and choose
the background colour explicitly.

H6195 on 1/1 below firmware 1.03.00 offers only the seven built-in scenes.  On 2/1 below 1.03.00 it offers every catalogue scene and selects each by its code, without an upload.
Protocol 1/2 supports scene uploads regardless of firmware.
Advertised 2/1 uses percentage brightness and offers Bloom and Shiny from firmware 2.04.00 on hardware 2.01.x
or 3.x except 3.04.x.

H6102, H6125 and H6127 from firmware 1.03.01 and H6117 from hardware 1.00.02 recognise additional
music replies and a static mode indicator that reports no colour.  H6125 and H6127 also use this reader
on earlier firmware with protocol 10/3.  Only a matching music code can identify a preset.

H6199 onboard music on 2/1, 3/1 and 4/1 accepts sensitivity 0–99 and defaults to 99.  Change saved values of 100 to 99 before applying.

Name-chosen H6159 controllers now report numeric colour temperatures instead of showing the accompanying RGB colour.
Name-chosen H6159 controllers below firmware 1.03.00 name their only music mode Dynamic, as H6138 and H6182 do.
H6181 retains Sunrise (49, 46).  Select Shiny instead of Radiant for music mode 49.
Name-chosen H6181 controllers outside hardware 1.x and H6181 on 10/1 below firmware 1.03.00 offer every catalogue scene and select each by its code, without an upload.
H6182 does the same on name-chosen controllers outside hardware 1.x and on 2/1 below firmware 1.03.00.
H613B, H613C, H613D and H613E on 10/1 below firmware 1.03.00 offer every catalogue scene and select each by its code, without an upload.
H6179 on 10/1 below firmware 1.03.00 offers every catalogue scene and selects each by its code, without an upload.
Name-chosen H6181 and H6182 controllers, and H6138, H6139 and H613B to H613E outside protocols 10/1 and 10/2, read a white report whose companion colour is not one of their whites as 2000 K, as the app does.
H617A, H618A, H6076 and H61E5 offer speed on every scene whose catalogue supports it, as the app does.  These scenes now play at their default speed until you choose another.
Scene speed now follows each model's own catalogue settings and applies only to a scene's first variant, as the app does.  Up to 92 scenes on H605C, H6097, H6099, H6117, H6125, H6127, H612A, H617C, H617E, H617F, H619A, H6199 and H8604 gain speed.  H618A, H7029 and H705A scenes such as Flower Field, Summer and Universe change their speed steps.  H617A, H618A, H6076 and H7025 no longer offer speed on later variants such as Lightning B, Volcano B and Halloween B.
H6181 retains Sunrise (49, 46).  Select Shiny instead of Radiant for music mode 49.
H6181 protocols 10/1 and 10/2 preserve zero in brightness queries.  Notifications still report at least 1%.
H6181 and H6182 use A1 on name-chosen controllers and A3 on `GBK_` names with a listed ID.
H618A now reads three sections per page on every protocol, firmware and hardware, as the app does.
Previously protocol 3/1 on hardware 3.08.01 with firmware 1.00.11 read four.
If sections appear shifted or missing after reconnecting, include both versions and the protocol ID in your report.
H6159, H6179, H617A, H617C, H617E, H617F, H6181, H6182, H618A, H6195 and H619A recognise exact
white swatches from 2000 to 9000 K.  Nearby RGB colours and pure RGB white remain ordinary colours.
H6006, H600A, H600B, H601C, H6022, H6159, H6179, H617A, H617C, H617E, H617F, H6181, H6182, H618A, H6195, H619A, H61E5 and H61F5 now
recognise hardware versions sent with or without the query tag.
`GBK_` names require 10/1 or 10/2 on H6181 and 2/1 on H6182; other names choose the controller.
H6179 requires 10/1 or 10/2 on `GBK_` names and 1/1 on every other name.
H6179 uses A1 for saved Basic and Mixed palettes on 1/1 and A3 on 10/1 and 10/2.
The 1/1 controller's `FE` upload prefix is not the activation slot.  Keep the same saved effect when upgrading.
H607C has a separate sketch
control that always activates 800.  Remove any explicit palette slot from H607C Paint automations.

H601C pairs recognised RGB swatches with their white temperature from 2700 to 6500 K.
Other RGB colours remain unpaired.

H600A, H600B and H601C now match H6006 and H6008.  Colour and white changes are confirmed by reading the light's mode.
H6006, H6008, H600A, H600B, H601C, H6020 and H6022 wait 120 ms before each scene upload packet only on hardware 1.x and 2.01, and never before palette packets.
H6020, H60A6 and H7046 pause 15 ms before each packet of a large upload.
H7020 music Rhythm starts in its soft style.
H6020 built-in drawn and painted scenes have a speed setting.
H6020 Romantic, Soothing, Stacking and Smudge scenes have a direction setting.
H6020 has a diagnostic sensor for its Bluetooth speaker name and the connected phone, and picks up sound and volume changes made on the lamp.
H6144 offers speed on 90 more scenes, which play at their default speed until you choose another.
Speed now changes brightness in the right part of 1 to 6 scenes, such as Downpour, Thrillers and Halloween, on H1771, H1A42, H1A43, H1AB2, H6042, H607C, H6097, H6117, H6125,
H617A, H617F, H618A, H6199, H61E5, H61F5, H66A0, H7020, H7025, H7029, H705F, H70C2 and H8604.
A picked colour that matches a white in the lamp's range is sent as that white, and may then show as a temperature, on H1771, H6042, H6046, H605C, H6072, H6076, H607C, H6097, H6099,
H60A1, H60A4, H60A6, H60B0, H60B2, H6199, H66A0, H7020, H7025, H7029, H7046, H705A, H705F, H70B1, H70C2 and H8604, and on H6102, H6117, H6125, H6127 and H6144 where they take section brightness.
Scene uploads on these lamps, except H70B1, wait 120 ms before each packet on hardware 1.x and 2.01; most layered and painted uploads wait on 1.x.
Layered effects built from scratch on H7020 and H7029 do not wait; their templates do on 1.x.
Layered uploads on H6042, H6046, H6053, H6072, H6076 and H607C wait on 1.x and 2.01.
H1771's two-section editor starts with both sections on, each breathing at 1700 K.
H605C no longer offers camera position, which the app does not offer for it.
H6199, H605C and H8604 music effects start with the style last used, and on H605C and H8604 the colour too.
H6046 and H6053 start Vivid, Rhythm, Strike and Vibrate in the fixed colour the bars last reported, unless you choose a colour or automatic colour.
H6042 has updated speeds for seven scenes: Cornfield, Ripple, Christmas, Halloween, Easter, Warm and Falling in Love.
H6022 plays 29 scenes, such as Aurora and Milky Way, at their listed default speed until you choose another; their layers used to keep their own speeds.
H607C and H6022 have a `start_breathing` action with optional colours for each step, including the second hold of `balance`.
H6053, H6117, H6125, H6127, H6138, H6139, H613B, H613C, H613D, H613E, H6144, H6159, H6179, H6181, H6182, H6195 and H6199 wait 120 ms before each A1 palette upload packet on every hardware version.
H6138, H6139, H613B, H613C, H613D, H613E, H6159, H6179, H6181, H6182 and H6195 wait 120 ms before each scene upload packet only on hardware 1.x and 2.01.
H612A sends a picked colour that matches a white from 2700 to 6500 K as that white, for the whole strip and for sections.
H61F5, H1A42, H1A43 and H1AB2 do the same across their own white range, and H61E5 does so only for the whole strip.
H61E5, H61F5, H1A42, H1A43 and H1AB2 wait 120 ms before each scene upload packet only on hardware 1.x and 2.01.
A colour that matches a white in the lamp's range is now kept as that white in H1A42, H1A43, H1AB2, H6020, H61E5 and H61F5 button presets.
Fountain on H61E5, H61F5 and H70C2, and Day and Night on H1A42, H1A43, H1AB2, H61E5, H61F5, H66A0 and H70C2, start with no pieces on lengths too short for one.  Day and Night then offers no piece choice.
H70C2 Day and Night starts at speed 28 and offers speeds 1 to 40; its number of pieces is fixed.
H6138, H6139, H613B, H613C, H613D and H613E send a picked colour that matches the white table with its temperature.
H6179 names scene 8 **Twinkle** (was Blinking).
H605C strip direction now uses the register the app's settings page uses, so the diagram you choose is the one shown there.
H6097 and H6099 no longer offer a camera position setting, which the app does not offer for them.
H66A0 section brightness now sets the whole side holding each chosen section, as H6099 does.
H6199 blank screen uses a five-minute same-tone delay when the lamp's current delay is unknown.
H6199 palette music effects run at the app's one speed.  Change a saved speed other than 50 before applying.

H1771 retains the [owner-reported](https://github.com/teh-hippo/ha-govee-led-ble/issues/558) behaviour from `1f8be35b`.
It keeps the numbered switch IDs and labels them Main and Back.  The reference header sends `33 36 00 <0|1>`
for main and `33 36 01 <0|1>` for back.  In the combined `36` record, bits 0, 1 and 2 are master, source 0
and source 1 respectively.  Standalone `AA 36` instead reports two separate source bytes.
Only `EE 30` notifications with subtype `01` update power and both source switches.
The colour preview gates the first three positions on source 0 and the last on source 1, but its artwork
labels the three as back and the single position as main.  Physical mapping remains unconfirmed.
The reference reads static mode `0D`; hardware 3.08.01 with firmware 1.00.09 reported `AA 05 15 00 08 98`
at 2200 K.  Both replies are accepted without a version gate.  Static writes use `15`.
Effect Off restores colour, relative brightness and source power.
H1771 no longer offers Gradual, because the app keeps that switch off for this lamp.
All 81 catalogue scenes remain available.  The eight sleep scenes now upload before they start, as in the reference.
Studio offers four first-section and sixteen second-section presets.  Basic derives the first section from
the second's temperature or colours.  Advanced permits independent sections, including switching one off.
Authored effects start at DIY code 254 only after upload acknowledgement.

H6097 and H6099 now restore the last reported picture settings when returning to Video, including after a reconnect
with the same identity.  Reloading the integration clears those settings.
H6099 now matches H6097 in music and white.  Changing only sensitivity sends the selector without resending the effect,
and sections show the white tint while the lamp reports a colour temperature.

H66A0, H8604 and H607C can now set each DreamView member's brightness and connection, for up to ten members.

H1771, H1AB2, H6020, H6053, H6072, H6076, H60B0, H60B2, H61E5, H61F5, H705F and H70C2 can now control an existing
music DreamView group: switch it, set each member's brightness and connection, or use one brightness for them all.

H1A42, H1A43, H1AB2, H61E5, H61F5, H6199, H705A, H705F, H70B1, H60A1, H60A4, H70C2, H7020, H7025, H7029 and H7046 take power from the low bit of every `EE 30` report, whatever its subtype.
H60A6 takes whole power and both part switches from every `EE 30` report, whatever its subtype.
H6006, H600A, H600B, H601C, H6042, H6102, H6117, H6125, H6127, H612A, H6144, H6159, H6179, H617A, H617C, H617E, H617F, H618A and H619A ignore `EE 30` reports, as their app pages do.
H70C2 Paint now always starts as number 800, as the lamp's own sketch control does.  Remove any explicit slot from H70C2 Paint automations.
H70C2 with firmware 1.00.10 or later can play its sound wave and clap games with the new `start_game` action, and start or stop a clap round with `start_game_round` and `stop_game_round`.
H70B1 Studio now builds the curtain's own effects: Smudge, Spin, Undulate, Flow, Random, Stacking and Linearity, with their variants.
H70B1 Rhythm offers Individual groups, each with its own area and colours.  Bloom and Fireworks offer a background colour.
H70B1 can import a GIF.  Studio fits as many frames as the curtain can hold, spread evenly through the GIF.
H70B1 curtain effects now start with the same values as the app.  Bloom and Fireworks backgrounds are now the app's dimmest white.
H70B1 Spin accepts one colour, and Candy Crush needs three colours.
H70B1 Lollipop and Windmill take one colour, keeping three portions round the centre.  Flexing, Layer, Fill and Bouncing Ball take one colour.
H70B1 Bloom brightness goes down to 1.  GIF imports keep as many frames as the app does.
H70B1 drawings can hold text layers of up to 50 English letters, digits and common punctuation, and a still picture can fill a painted layer.

On older H6102, H6117 and H6127 controllers, Studio no longer offers an automatic colour for Spectrum and Rolling.
Those controllers only take a fixed colour, and **Automatic** played red.

On H6097 and H6099, choosing **Game** or **Movie** for DreamView now selects that option rather than the other one.
Swap the choice in any automation that worked around it.

H66A0 now has the **Strip direction** select, with the same four installation diagrams as H6099.
H8604 now has the same **Strip direction** select.

On H605C, H6097, H6099, H6199 and H66A0, recovery checks **Camera status** only in video mode.
After a cold start in another mode the sensor can show `unknown` until the first report.
Switching to video on a held connection does not itself trigger recovery.  Reconnecting in video mode does.
Skipped reads do not erase a known status.  On H66A0, an unanswered white balance calibration
diagnostic no longer blocks setup.  The sensor keeps its last report or shows `unknown` if none has arrived.

H605C requires an advertised 1/1 or 1/2 pair.  Both pairs open the same controls.  Existing entries keep their data and
options but cannot connect on an unknown pair or a missing ID.
H605C, H6099 and H8604 section brightness now sets the whole side holding each chosen section: sections 1–3, 4–7, 8–10 or 11–14.
H605C and H6195 no longer offer power-on behaviour because the reference does not register that setting.
H605C treats negative video saturation reports as 1 and limits signed softness reports to 0–99 before editing other settings.
H605C, H6097 and H6099 blank screen now uses a five-minute same-tone delay when the lamp's current delay is unknown.
H605C on protocol 1/2 now leads a DreamView group of up to seven members with the module commands.
H605C, H6097, H6099, H66A0 and H8604 scene lists now leave out graffiti, native and composed catalogue scenes.

On the H6125 name-chosen controller, firmware 1.03.01 and later uses the standard Gradual command without a recovery query.
From firmware 1.06.00 and hardware 1.00.03, this route also supports relative brightness.
Video changes retain reported inline values rather than resetting them.  Where per-zone brightness is unavailable,
whole-strip brightness requires firmware 1.00.09, Wi-Fi firmware 1.00.04 and Wi-Fi hardware 1.03.30 or later.
The lamp must report the requested percentage before it is confirmed.
Setup and reconnect do not require a reply to the supplementary independent zone query.  If it goes unanswered,
the independent reading is unknown and Movie/Game still uses the zones reported with the video mode.
H6097 and H6099 now read and confirm Video edge brightness changes, preserving the two additional values
whether the lamp reports four or six slots.  Without a fresh reading, the change stops before writing.
H61F5, H61E5, H1AB2, H1A42 and H1A43 keep up to six presets that their own button steps through.
H6020 keeps nine.  H6022 and H60B0 keep up to six colours and eight scenes, with the colours always first.
H607C keeps six colours, and H6093 keeps eight scenes.
**Get lamp presets** reads them in order.  **Edit lamp presets** adds a colour, white or scene, reorders the list or removes one.
H61F5, H61E5 and H1AB2 also accept a colour for each segment.
H607C catalogue playback includes compose scenes and their speed options.  The lamp is on while
either the pole or the base is on, and switching one never lights the other.  Nine standalone music modes and a paired mode
are available.  Paired music allows independent pole and base colours, and each part now offers its own effects:
Torch on the pole, Whirlwind on the base, and Strike or None on either.  Each effect starts with its own colours.
Existing shared palettes apply to both parts unless overridden, and each selected mode determines its own colour limits.
H60B0 combined music can now choose the top and side effects separately, including None for either part.  Music DreamView groups use
switch and brightness settings without a video group identifier.  Existing native documents still need upgrade verification.
H60B0 Hopping music now offers a base colour and its relative brightness from 0 to 50, as the app does.  It starts with no base colour.

All 48 models in the master device table at `a00d1864` are registered.

H1A42, H1A43 and H1AB2 use the installed count for Paint and music, even above their nominal 12, 20 and 50 ICs respectively.
The paint editor shows every reported light.  A colour count, position count or position past 255 is sent as its remainder after 256, as the app does.
Section reads and writes use the installed count up to 5, 15 and 10 sections respectively.

On H1A42 (1/1 and 1/2), use editor variants 20–32 instead of selector 501 as a template ID.
Fire and Forest apply catalogue speed defaults.  Illumination (42) and White Light (43) are offered again, as in the reference.

H6093 replays main power, the projection switch, packed settings, brightness, RGB and catalogue selectors.
Only protocol 2/1 grants DreamView laser participation.  Track selection starts local playback;
pause and resume read the current selection independently of speaker volume and sound enable.
The historical Kelvin commands and layered authoring templates remain recorded but are not exposed.

H6199 and H8604 Video profiles must give each edge a relative brightness of 1 through 100, as the editor offers.
A saved or imported profile with 0 is refused until it is edited.

With HDR firmware, H8604 has a **Calibrate HDR colours** button.  The lamp picks new saturation and colour calibration
values, which replace the current ones.

H8604 has a 240-entry catalogue and replays both HDMI video encodings.
H8604 no longer offers Paint, which the lamp does not list among its designs.  Saved H8604 Paint designs no longer apply.
The six historical Wi-Fi identities reverse firmware and hardware in the saturation gate.
None exercises the positive case of firmware 2.02.11 or later with hardware 2.01.11.
Separate admission and readback cases exercise the corrected gate, not the historical transposition.

For H705A (#596), replay the installation probes against resolved identities,
not the union of commands in the historical declaration.  Protocol 1/1 offers refresh (`33 42`),
while 1/2 sets one to nine strings (`33 0F <count>`).  The historical unidentified profile permits
neither.  The reference settings screen checks for 1/1 and otherwise offers the count selector;
only 1/1 and 1/2 are registered.  A physical count report updates the displayed string count by
dividing by 12, not by the four lights used for a colour section.  The catalogue retains all 94
`master` scene ID pairs and adds one.

For H705A and H705F, nine strings is a configuration limit, not a readback limit.
A report of 120 lights gives 30 sections and eight pages without adding a tenth string option.
Below four reported lights, skip section pages and refuse section edits and static restoration.
The seven-byte colour mask bounds the integration at 56 sections (224 lights), not a verified hardware limit.

H7020 assumes one 15-bulb string until the light reports its count, then lays out 15 bulbs per string, up to 56 bulbs.

H7029 protocol 1/1 retains all 80 scene ID pairs.  Bulb count offers the app's totals: 8, 16, 23 or 24.
A light reporting any other total is laid out with that many bulbs, up to 56.
A light still reporting its factory value of 1 is laid out as 8 bulbs until a total is chosen.  Spin presets use four layers
and start through scene 510 rather than a DIY slot.
H7029 no longer offers music.  The light has no music modes of its own; the reference uses the phone's microphone.
Remove H7029 music effects from automations.
New H7020, H7029 and H705A Spin effects use the editor's seven colours and movement speed 248.

`set_segment_color_temp` works only on lamps whose controls set white on individual sections: H1771, H1A42, H1A43, H6042,
H6046, H6053, H6097, H6099, H60A6, H60B0, H60B2, H61F5, H66A0, H7025, H7046 and H705A.  Other lamps set white as a whole.

H7020 and H7029 reverse direction between presets.  H705A starts both presets with the same directions.

Some music modes now need more colours, as in the reference: Spring (2) and Meteor (4) on H61F5, H1A42 and H1A43;
Skittles, Fusion and Separation (2), Candy crush (3) and Shiny (4) on H6072 and H6076; Bloom and Flowing light (2)
and Luminous (4) on H60B0; Sprawl and Graffiti (2) on H70C2.  Add colours to saved profiles that have fewer.
H7020 rhythm was sending Calm for Dynamic and Dynamic for Calm.
Energetic takes a fixed colour on H1A42, H1A43, H1AB2 and H61F5.  H66A0 Rhythm and Bloom start as Calm; choose Dynamic
to keep the livelier style.
On H6072 and H6076 firmware with the extended music list, Energetic starts in red.  Choose Automatic in Studio and save it
as the default for several colours.
H6097 and H6099 Energetic can now use automatic colour or one chosen colour, starting on red.
H617A, H617C, H617E, H617F, H618A and H619A name their layer templates as the app does, for example Brilliant1.
H6053 on 1/1 has six colour pieces on any hardware from 1.00.00 with firmware from 1.00.12.
H6042 takes its power from its bars: it is on while either bar is on.  Home Assistant checks the bars instead of the main power.
H6046 and H6053 take their power from their bar switches in the same way.
H1A42, H1A43, H1AB2, H6046, H6053, H6072, H6102, H6117, H6125, H6127, H612A, H6138, H6139, H613B, H613C, H613D, H613E,
H6144, H6159, H6179, H617A, H617C, H617E, H617F, H6181, H6182, H618A, H6195 and H619A change the sensitivity of a music preset without uploading it again.
H1AB2 Day and Night music starts at speed 50 and accepts 1 to 100.
H6020, and H607C's pole and base choices, list music effects in the lamp's own order.
H66A0 Chase starts at speed 100 with red, green and blue.  Its own palette effects are named Padding, Battle1, Battle2, Flexing, Smudge1 and Smudge2.

H6102 from firmware 1.03.01 and H6144 use a 20–254 brightness register on 1.x hardware and percentages
on other or unknown hardware.  Earlier H6102 firmware always uses 20–254.
Below firmware 1.03.01, every H6102 controller offers only its own music, palettes and scenes, without Paint or layer templates.
Its palette uploads then wait 300 ms before each packet on any hardware.
From firmware 1.03.01, a name-chosen H6102 offers the device page's basic and mix palettes over A1 and no music, and a listed ID offers the editors that ID selects.
A name-chosen H6102 no longer queries Gradual on connect.
H6102 then waits 120 ms before each A1 palette upload packet and each scene write on hardware 1.x or 2.01.
On hardware 1.x it waits 120 ms before each Paint and layered effect write.
On hardware 1.x it waits 300 ms before each uploaded music write on protocol 1/x from firmware 1.07.00.
It sends authored layered effects with brightness algorithm 1 where it offers section brightness.
From firmware 1.03.01, an unsolicited H6102 brightness report of zero shows the lowest level.  Earlier firmware shows zero.
H6144 offers versioned layered scenes such as Green Reign only on controllers that support individual section brightness.
H6144 offers Paint on every firmware.  Without section brightness it always starts as number 800.
On protocol 1/x, H6144 waits 120 ms before each scene write on hardware 1.x or 2.01.
On hardware 1.x it waits 120 ms before each Paint and layered effect write.
H6144 offers uploaded music on protocol 1/x with hardware 1.x from firmware 1.07.00, and on 2/1 with hardware 2.01 from firmware 2.04.00.
Other H6144 controllers offer only the built-in music modes.
On hardware 1.x it waits 300 ms before each uploaded music write on protocol 1/x.
It sends authored layered effects with brightness algorithm 1 where it offers section brightness.
H6125 and H6127 use a 6–254 brightness register on 1.x hardware, including 1.00.04.
H6102 and H6127 below firmware 1.01.20 no longer offer the Snow scene.
H6125 on protocols 10/1 and 10/2 no longer offers section brightness below firmware 1.03.01.
H6117 on protocols 2/1, 2/2 and 3/1 with hardware below 1.00.02 offers section brightness from firmware 1.03.18.  The lamp does not report it, so Home Assistant shows the last value it set.
They use percentages on other or unknown hardware, regardless of protocol or firmware.
H6138, H6139, H613B, H613C, H613D, H613E and H6159 wait 300 ms before each music write on hardware 1.x where they offer Bloom and Shiny.
H6195 on 1/1 or 1/2 waits 300 ms before each music write where it offers Bloom and Shiny.  On 2/1 it sends music writes without waiting.

H6102, H6117, H6125 and H6127 read mode 0xF0 as day sync rather than music.

On H6102, H6117, H6125 and H6127 controllers using the shared section reader, refreshing sections
keeps the active white temperature.  When the lamp reports zero Kelvin, fresh section colours take over.

On H6125, protocol 10/3 uses 2000–9000 K even on early firmware.
Other registered protocols change from 2700–6500 K to 2000–9000 K at firmware 1.03.01.
Below firmware 1.03.01, every H6125 controller offers only its own music, palettes and scenes 4, 5, 7–10, 15, 16, 21 and 22.
Only protocol 10/3 also offers Paint and the 13 layer templates there.
From firmware 1.03.01, a name-chosen H6125 offers the device page's basic and mix palettes over A1 and no music, and a listed ID offers the editors that ID selects.
From firmware 1.03.01 H6125 waits 120 ms before each scene write on hardware 1.x or 2.01.
On hardware 1.x it waits 120 ms before each Paint and layered effect write.
On hardware 1.x it waits 300 ms before each uploaded music write on protocol 1/x from firmware 1.07.00.
It sends authored layered effects with brightness algorithm 1 where it offers section brightness.
From firmware 1.03.01, an unsolicited H6125 brightness report of zero shows the lowest level.  Earlier firmware shows zero.
On protocol 1/1 the local scene list then includes Sunrise and Sunset, but not Halloween or Work [Legacy].
Catalogue uploads start at firmware 1.04.00 on 1/1 and 1.03.01 on 1/2.

The original H6127 controller uses 2700–6500 K, or 2000–9000 K on protocol 10/3.  Firmware 1.03.01 switches to fifteen sections and 2000–9000 K.
Before that switch, protocol 10/3 supports blending, and every H6127 controller offers only its own music and scenes.
Protocol 10/3 already offers all eight palette effects, mixes, Paint in any slot and the 13 layer templates; the others offer the lamp's own palettes and no templates.
From firmware 1.03.01, a name-chosen H6127 offers the device page's basic and mix palettes over A1 and no music, and a listed ID offers the editors that ID selects.
Name-chosen H6102, H6125 and H6127 controllers with fifteen sections send Gradual as protocol 1 does and make no recovery query.
With a listed ID, H6127 offers Paint on every firmware.  Without section brightness it always starts as number 800, except on protocol 10/3.
From firmware 1.03.01 H6127 waits 120 ms before each scene write on hardware 1.x or 2.01.
On hardware 1.x it waits 120 ms before each Paint and layered effect write.
On hardware 1.x it waits 300 ms before each uploaded music write on protocol 1/x from firmware 1.07.00.
It sends authored layered effects with brightness algorithm 1 where it offers section brightness.
From firmware 1.03.01, an unsolicited H6127 brightness report of zero shows the lowest level.  Earlier firmware shows zero.
Its single section reports a positive temperature but no direct RGB in the mode reply.
Music palettes offer Rhythm, Spectrum and Rolling.
The original editor uses multipart palette transfers, even on firmware
1.01.16 through 1.01.19 where historical playback used an inline four-colour command.  Mixed palettes
require 1.01.20.

H60B0 combined scenes still start at scene 510.
H60B0 whites picked for the top or side light now keep their temperature, and ripple scene speeds match the app.
H60B0 top light, and side light when all eight sections match, that report a colour temperature's tint now show that temperature, as the app does.  Otherwise each side section shows its reported colour.
H60B0 Studio now offers each of the lamp's Basic effects as a fade, and new fade templates replace the old whole and side fade templates.
On protocol 1/3, H60B0 Studio also offers the top Fade, Breathe, Rainbow, Twinkle and Jump with their flow rate and Clockwise, Anticlockwise or Turn back direction; the old Top fade template is replaced.
Each top effect also has a template that plays a side effect at the same time, and only that combined side Meteor offers Colourful.
Change saved fades that target `whole` on protocols 1/1 and 1/2, or `side` on protocol 1/3, to target `fade`.
On protocols 1/1 and 1/2, H60B0 Studio now offers the top Fade, Breathe, Rainbow, Twinkle and Jump with their flow rate and direction,
and each Basic effect on the side alone or alongside a top effect.
Change saved fades that target `side` on protocols 1/1 and 1/2 to target `side_fade`.
When switching H60B0 lights individually, leave at least one source on.  On protocols 1/2 and 1/3,
turn one source off before enabling a third.  Protocol 1/1 allows switching directly between top and bottom.
H6046 now requests the current mode with selector `01` instead of `00`.
H6046 selects White Light directly without uploading an effect first.
H605C and H6199 Video profiles accept blank-screen delays of 5–59 seconds or 1–5 minutes for low brightness, and
2–30 whole minutes for same tone.  H8604 accepts 15 seconds, 30 seconds or 1–5 minutes.  Change other saved delays before applying.
H605C, H6097, H6099 and H8604 accept palette speeds from 1 to 100 for both Basic and Mixed.  Change saved speeds of zero to 1 before applying.
They list Music last, after Chase.  A new Chase starts with red, green and blue, and on H8604 at speed 100, as the lamp's editor does.
H6042 and H6046 palette effects accept speeds from 1 to 100 for both Basic and Mixed.  Change saved speeds of zero to 1 before applying.  H6042 lists Jumping before Breathe.
Basic Music hides the sensitivity slider on H605C, H6097, H6099 and H8604.  New designs use 50 and saved designs keep their stored value.
On H70C2, Stacking and Colorful are Basic-only and require a speed of at least 1.  Other Basic styles accept zero.
H70C2 keeps saved Day and Night settings and custom Sprawl colours.
On supported music programmes, changing only sensitivity in Live no longer resends the entire design unless the lamp needs resynchronising.
H6199, H619A, H61F5, H66A0, H7020, H7046, H705A, H705F, H70C2 and H8604 now recover sensitivity, style and colour
where the active music programme reports them.  Music commands are unchanged.
H60A1 reads panel brightness on connection and offers brightness for each segment.
H60A1 no longer offers a colour temperature, as in the app.  Automations that set one must set a colour; a white picked as a colour is still sent as white.
H6022, H6072 and H6076 now update power even when the lamp sends a different detail prefix.
H6022 now offers the Gradual switch and sends `#FFF9FD` as RGB rather than white.

H6020 and H60B0 now get both BLE versions in the combined connection reply rather than separate queries.
H6020 still checks section changes with standalone page reads.  Only protocol 1/3 offers the touch-key switch.
H6020 now offers **Bluetooth speaker** and **Energy saving** switches.  Pairing, pairing sound, pairing light effect,
silent power-up, indicator light (firmware 1.00.25 or later), wake on touch (firmware 1.00.39 or later) and shield mode
are available but hidden.  **Disconnect speaker** is shown and works only while a phone is connected to the speaker.
**Forget phone** also drops the phone's pairing, and works only while a phone is connected.
Shield mode needs firmware 1.00.36, hardware 3.06.02, Wi-Fi firmware 1.02.21 and Wi-Fi hardware 1.05.04 or later.
Switching the speaker on also starts pairing.
H6020 now offers its speaker's **White noise** sounds, a **White noise enabled** switch and **Speaker volume**.
H7029 now reads the colour temperature the lamp is showing from its mode reply.
H6102, H6117, H6125, H6127, H612A, H6144, H617A, H617C, H617E, H617F, H618A, H619A, H6199, H61E5, H61F5, H1A42 and H1A43 list
music palettes last, and a new Chase starts with red, green and blue at speed 100.
H6127 below firmware 1.01.20 offers eight colours a palette, the Rhythm style and the Snow Flake scene, as from 1.01.20.
H61F5 Paint covers every light the lamp reports, up to 280.
H6020 now shows **Battery** and **Temperature** sensors from the combined reply and the lamp's battery reports.
Battery shows charging, charged, standby, energy-saving standby or one of five levels, as the Govee app does.
Energy-saving standby needs energy saving on, and follows the **Energy saving** switch as soon as it changes.
Temperature shows **Too hot** while the lamp warns that it is overheating.
H6020 now offers its built-in music effects, with colours and settings in Studio.  Firmware 1.00.25 replaces Rhythm
with Beat A and Beat B, and adds a background to Dandelion.
The main H6093 light now switches the whole lamp, speaker included.  A new **Projection** light switches only the projection,
and is on when both are on.  To turn off the picture but keep the sound playing, automations should use **Projection**.
H6093 now offers a hidden **Speaker pairing** switch.  On protocols 1/2 and 2/1, a hidden **Disconnect speaker** button is available only while a Bluetooth speaker is connected.
On H6093 protocols 1/2 and 2/1, the **Stars** and **Aurora** lights now edit Home Assistant's copy of the last look edited.
H6093 scenes now start with the sound the app links to them, such as Song of Insects with Forest, and a scene kept on its button keeps that sound.  Turn it off with the sound switches.
H6093 local sounds now use the app's names, such as Deep Sea and Drizzle; automations that select a sound need the new name.  The two aurora channels are now Aurora waves and Aurora flows, and the change types are Gradient, Breathe, Rainbow and Twinkle.  H6093 projection effects are now Gradient, Breathe, Twinkle, Alternate and Starry Sky.  Saved H6093 projection designs that use an old name no longer apply; choose the effect or change type again and save.
H6093 volume starts at 1, as in the app; pause the sound to silence it.
H60A6 plain scenes and every H6093 scene wait 120 ms before each write on hardware 1.x and 2.01.
H6093 adds live controls for flicker, movement, and the aurora's flow speed, change type and effect speed.
On protocols 1/2 and 2/1, **Aurora channels** can be split.  **Aurora waves** and **Aurora flows** then set the colours, and the Aurora light takes none.
H6020 now reads its music sensitivity back from the lamp.
H1AB2's **Sparkle** template now moves through seven colours.  **Colorful meteor shower** starts with the rainbow on its first three groups.
H6046 and H6053 now read back a music colour shared by both bars.
H607C and H6022 add buttons for guided breathing: **Start relaxing**, **balance**, **focus** and **quick breathing**, and **Stop breathing**.
Their duration, maximum brightness and light off at the end can be chosen before starting.
H70B1 built-in scenes are now uploaded as scenes rather than as drawings.  Fifteen painted H6020 scenes now number their layers in order.
H6020 now updates the gradual transition switch from static colour replies as well as separate switch reads.
H6020 sends matching white swatches with their colour temperature for both the whole lamp and selected sections.
On H6020 protocols 1/1, 1/2 and 1/3, Top and Base can switch independently.  The whole light is on when either is on.

On H6076 from firmware 1.02.00, changing only sensitivity in Live no longer uploads the music preset again.
H6042, H6046, H6076 and H607C now offer layered effects.  H6053 offers them from firmware 1.01.00, and H6072 only with section dimming from firmware 1.01.00.

H612A, H617A, H617C, H617E, H617F, H618A and H619A no longer pause between palette upload packets.
On hardware 1.x they wait 120 ms before each Paint and layered effect write.
On hardware 1.x and 2.01 they wait 120 ms before each scene write.
Their 13 layer templates, IDs 20–32, now appear under **Effects** with the lamp's own names and send the settings the
lamp expects.  Authored layered effects keep the brightness algorithm each layer was given.
H1A42, H1A43, H6117 (with a listed ID from hardware 1.00.02, from firmware 1.04.00 on 1/1 and 1/2), H6102, H6125 and H6127 (with a listed ID from firmware 1.03.01, or 1.04.00 on 1/1), H6144, H61E5 and H61F5 offer the same 13 layer templates under **Effects**.
Brilliant / Colorful 1 and 2, Colorful Sky, Meteor 1 and 2, Meteor Shower 1 and 2 and Shine are now Brilliant1 and 2,
Colorful starry sky, Colorful meteor1 and 2, Colorful meteor shower1 and 2 and Sparkle.
The short scene list on H6102, H6117, H6125, H6127 and H6144 now uses the names Twinkle, Snow Flake, Energetic and Rainbow, as in the app.
H1A42 sends its own settings for Brilliant, Colorful meteor, Sparkle and Bloom.
On these lamps the numbered templates are now named without a space, as the lamp's app names them:
Brilliant1 and 2, Colorful meteor1 and 2, Colorful meteor shower1 and 2, Bloom1 to 3 and Stack1 and 2.
H66A0 names its layer templates the same way: Colorful meteor1 and 2, Colorful meteor shower1 and 2, Bloom1 to 3 and Stack1 and 2.
On hardware 1.x, H1A42, H1A43, H1AB2, H61E5 and H61F5 also wait 120 ms before each Paint and layered effect write.
H1AB2 names Shine as Sparkle, Meteor Shower as Colorful meteor shower and Accumulation and Accumulation Return as Stacking1 and Stacking2.
H70C2 offers seven templates, IDs 21–27: Brilliant, Colorful starry sky, Colorful meteor, Colorful meteor shower, Sparkle,
Bloom and Stack.  They start from the chosen DIY number.
Automations and saved effects that name an old template must use the new name.
Layer templates now open on simple settings such as colours and speed instead of separate layers, as in the app.
Each colour setting takes up to 8 colours and some need at least 2 to 5.  Saved templates keep these settings.
On H1AB2, the first three meteors in Colorful meteor shower are now a fifth of the strip long.

H6199 offers layered effects on protocol 4/1, or from firmware 1.06.01 on hardware 1.x and 1.07.02 on other known
hardware.  On hardware 1.x and 2.01.xx it waits 120 ms before each write of a scene request.  Palette packets never wait except on protocol 1/1.
On hardware 1.x it also waits 120 ms before each layered effect write.
On protocol 3/1 below those firmware versions, H6199 no longer offers layered effects.

On H6046 and split H6053 bars, a segment brightness adjustment is refused if any selected segment belongs
to a bar reporting a uniform white temperature.  Use the main brightness control or switch that bar to RGB.
H60B2 heads show a reported colour temperature's tint at full level, as the app does.
H60B2 palette effects use the same Studio editor as other lamps, with direction as a style.
Recreate H60B2 palette effects saved from the previous editor; there is no migration.
Before firmware 1.03.01, H6102 and H6127 exclude Stream, Flow and Chase.
Basic accepts up to eight colours.  Mixed needs 1.01.20.

On H6117, H6125, H6127 and H6195 the A1 palette upload prefix stays `FE` regardless of the effect's number.  A3 uploads omit that prefix.
On H6127, protocol 10/1, 10/2 and 10/3 use the A3 upload for custom palettes on all firmware.
These saved palettes appear by name in the light's effect picker.

Reconcile the actual release and candidate at publication; this dated comparison is not a live registry.

H6072 now displays 2200–6500 K in Home Assistant.  Automations requesting colour temperature use this
range instead of the historical 2000–9000 K command range.  The wire range is unchanged.
On H6072 without section dimming, whole-lamp white now sends `ff 00` instead of the RGB mask `00 ff`.
RGB and partial section selections are unchanged.

H1A42 and H605C refresh displayed section colours on white reports without treating them as confirmed section readings.
H1A43, H1AB2 and H6042 show the reported white tint at full relative brightness until each section page supplies its own colours and levels.
When the two H6042 temperatures disagree, the bars reuse the last matching temperature.
H6042 also updates power from periodic bar reports, showing the light as on when either bar is on.
H6046 now checks each bar's power regularly, so a bar switched outside Home Assistant shows its new state.
On H6046 and H6053, an unrecognised bar report now shows both bars off and either bar can be switched.  **Effect Off** puts back section levels above 100% as the bars reported them.

H1A43 retains all 161 catalogue ID pairs and labels from `master`.  Fire and Forest now use the catalogue
speed defaults.  Piano Keys starts with 15 keys rather than 10 at the nominal 20 lights.
Shortened strips expose one section per installed light up to 15.  Paint still addresses each physical light.
Choose a DIY slot from 1 to 240 for Paint and palettes.
Where `master` required only power, brightness and colour mode, H1A43 setup now also waits for firmware,
hardware, installed light count and segment replies.  Missing replies can delay setup.

For H1AB2, select Sparkle by editor ID 15 rather than `template:layered:shine`.
H1AB2 no longer accepts Music, Chase or the Sections variant of Blinking in Basic or Mixed palettes.
Shine and Meteor Shower (16) start scene 2002.  Spin (17) starts temporary DIY 254.
Paint sends direction codes rather than the catalogue IDs 57–62 used by `master`.
Paint lists its styles in each lamp's own order: Clockwise, Counterclockwise, Cycle, Gradient, Twinkle, Breathe.
Paint brightness now starts at 1, except on H60A6.  Automations that send Paint brightness 0 must use 1 or more.
H1AB2 Paint starts on a white background, as the lamp's own Paint page does.
H66A0 Paint speed runs from 1 to 100.  Saved H66A0 Paint designs with speed 0 no longer apply; set speed 1 or higher.
H60A6 Paint offers a background brightness from 1 to 100.  Saved H60A6 Paint designs without it no longer apply; open them, set the background brightness, and save.
The black background and physical light addressing are unchanged.
Short strips retain the editor's selection counts and implicit full width instead of fitting Shine to installed length.

For H6117 (with a listed ID from hardware 1.00.02, from firmware 1.04.00 on 1/1 and 1/2), H6125, H6102 and H6127 (with a listed ID from firmware 1.03.01, or 1.04.00 on 1/1), H612A, H617A, H617C, H617E, H617F, H618A, H619A, H61E5 and H61F5, select an editor template by ID 20–32
where offered, not the historical generic template IDs 501–507.
The latter are scene selectors for saved effects.  Variants in the same family share their selector,
so readback confirms the family but cannot distinguish its variants.
On H612A, H617A, H617C, H617E, H617F, H618A and H619A, saved designs that still refer to the old template IDs may need
to be recreated.

Before the first stable 10.x release, verify the upgrade paths below and independently assess every model
against the relevant [regression cases](regression-cases.md).  For routine changes, review affected paths only.
In particular, do not assume the following are compatible:

- **Effect names:** master's scene aliases (`Scene: X`, `X [Scene]`, `Built-in` forms), legacy music slugs and the
  reserved names; automations call these.
- **Scene names from other catalogues:** H617E users know some scenes by H617A's names.
- **Saved Studio items** made for another model, those stored under model-named kinds (`h617a_painted`,
  `h6179_single_diy`, …; the design names kinds for their shape), and stored effect names that collide with built-ins.

### Release inventory against `22b985b7`

This compares software contracts, not the reference or observed lamp behaviour.
Every SKU in the [release contract](https://github.com/teh-hippo/ha-govee-led-ble/blob/v7.41.0/custom_components/ha_govee_led_ble/effect_contracts.py)
declared `scene_builtin`.  Additional distinct persistent kinds before profile filtering:

- **P** `scene_palette`, **L** `scene_layered`, **D** both `h617a_single` and `h617a_multi`, **T** `h617a_painted`.
- **M** `music_profile`, **V** `video_profile`, **A** `advanced`, **W** `workshop`, **N** `native_effect`.
- **H** both `h6179_single_diy` and `h6179_mixed_diy`, **Y** `palette_diy`.

**Exact** counts distinct `(name, scene_id, effect_id)` triples in the
[release catalogues](https://github.com/teh-hippo/ha-govee-led-ble/tree/v7.41.0/custom_components/ha_govee_led_ble/scene_catalogues)
also present as `(base_label, *scene.template)` in [scene entries](../custom_components/ha_govee_led_ble/effect_names.py)
across the union of [model outcomes](../custom_components/ha_govee_led_ble/models/product.py), with scenes enabled.
Duplicates by name can have different IDs.  A match proves neither unique selection nor saved playback;
a miss can mean relabelling or different template IDs, not necessarily a lost scene.

**Entry**: `8` means the version 8 model key resolves, not that setup succeeds.
All registered rows read firmware and hardware.  Extra inputs from `required`: **ID** means a rule considers
the advertised protocol ID; **IC** installed light count; **S** configured strings.
**Absent** means no registered target for setup, names or playback.

| SKU | Extra kinds | Exact | Entry and identity |
|---|---|---:|---|
| H1771 | NM | 81/81 | 8 |
| H1A42 | TDM | - | 8 IC |
| H600A | PD | 63/63 | 8 |
| H601C | PD | 66/66 | 8 |
| H6046 | PLDMAW | 74/76 | 8 |
| H605C | PLTDMVAW | - | Absent |
| H6072 | PLTDMA | - | Absent |
| H6076 | LTDMAW | 106/110 | 8 ID |
| H607C | LNTMW | - | Absent |
| H6097 | PLTDMV | - | Absent |
| H6099 | TDMV | 88/240 | 8 IC |
| H60A1 | LD | 77/79 | 8 ID |
| H60A6 | N | 86/86 | 8 ID |
| H60B0 | LNM | 111/111 | 8, ID.  Without a registered protocol pair, power and brightness only. |
| H6102 | PLTDMA | 88/240 | 8 ID |
| H6117 | PLTDMAW | 88/240 | 8 ID |
| H6125 | PLTDMAW | 88/240 | 8 ID |
| H6179 | HM | 0/83 | 8 |
| H617A | PLTDMAW | 77/83 | 8 |
| H617C | PLTDMAW | 88/240 | 8 |
| H617E | PLTDMAW | 88/240 | 8 |
| H617F | PLTDMAW | 88/240 | 8 |
| H6181 | PDM | 79/83 | 8 |
| H6199 | PLYMVAW | 88/240 | 8 ID |
| H619A | PLTDMAW | 88/240 | 8 |
| H61F5 | TDM | - | Absent |
| H66A0 | TDMV | 151/155 | 8 IC |
| H7020 | LDAM | 50/51 | 8 ID S |
| H7025 | LDM | 104/114 | 8 S |

[Saved content](../custom_components/ha_govee_led_ble/effects/content.py) retains the three scene kind names.
Older Paint, music and native documents are not converted for playback.

H60A6 native preset 15 (Finger sketch) uses family 798 and selector 254.  Direct Paint uses selector 800.
Spatial saves motion settings separately from native imports.  Existing native DIY imports keep selector 254.  Unsupported motions are not substituted.
H60A6 Spatial motions now save a background colour and offer Spin 1 and Spin 2.  Graffiti saves as a drawing.
H60A6 Graffiti drawings saved on v10.0.0-rc.1 to rc.5 use the old 144-pixel layout without layer brightness and are now rejected.  Recreate them in Studio.
Saved palette and combined palette effects now store each effect's style as `style` rather than `variant`.
Effects saved with `variant` are refused when applied.  Recreate them in Studio and save them again.
On protocols 1/2 to 1/4, H60A6 offers ring calibration buttons: **Begin ring calibration**, **Turn ring left** or **Turn ring right** until the ring lines up, then **Finish ring calibration** or **Cancel ring calibration**.
On protocol 1/2, H60A6 no longer offers whole-lamp white, as the app does.  Choose a colour instead.
On protocols 1/3 and 1/4, setting a temperature on any H60A6 ring section sets the whole ring, and dimming a section of a ring showing one white dims the whole ring, as in the app.
Lamps the app colours in more than one piece now refuse RGB 1, 1, 1 (the app's no colour) for the whole lamp, as the app does.  Chosen sections still take it.
Lamps whose pieces follow their light count take it until they report that count.
H6053 counts as one piece on protocol 1/1 unless the hardware is 1.00.00 or later with firmware 1.00.12 or later, so other bars on 1/1 still take no colour for the whole lamp.
H60A6 offers no music.  The light has no music modes of its own; the app's music tab uses the phone's microphone.
H60A6 native presets now carry the app's names: Flow1 to Flow4, Diffuse, Gather, Scanning1, Scanning2, Breathe1, Breathe2, Spin1, Spin2, Gradient Block, Fade and Finger sketch.
H60A6 Spatial flows turned up, down or left now send the flow the same way the app does.
H60A6 Gradient Block keeps its minimum blocks below its maximum.  Saved designs with the two equal no longer apply.
H60A6 Flow, Diffuse and Gather call their switch **Reverse**.
H60A6 Paint and drawing uploads now pause between packets.
H607C's two-part effect can leave the pole without an effect.
H7046 drawings offer all nine movements and speed 0.
The H60A6 Valentine's Day scene shows its background where it showed black.
H60B0 on protocol 1/3 needs at least two colours for every side and top fade except Top jump.  Saved fades with one colour no longer apply.
H60B0 fade templates start with seven colours.  On protocol 1/3, side Gleam starts on a black background and side Meteor at speed 25.
H6093 projection designs with the aurora off keep both aurora channels, both off.
Saved designs keep their names and templates.  These names are now reserved for new saves.
The v7.41.0 native validator accepted only families 797 and 798 for H60A6.
Earlier rebuilds offered preset 15 as family 774, which belongs to H70Dx.
Studio saved copies as authored content without a source template or model, so even a matching preset ID
cannot distinguish those copies from foreign content.  They remain stored unchanged but cannot play on H60A6.
Start from the corrected Color Painting preset and save a new copy.
The remaining non-scene kinds have no equivalent conversion.  Do not rename their JSON keys to force playback.
Back up the library and recreate affected effects where available.

The [release checks](../tests/models/test_release_catalogues.py) exercise `Scene: X` and `X [Scene]`
with one example per registered SKU.  Use the current displayed name rather than assuming a saved template still works.
`Built-in` qualifications depend on the displayed collision label.  Recheck music and video names separately.
H7020 needs protocol 1/1 or 2/1 for its string controls.

[Entry setup](../custom_components/ha_govee_led_ble/__init__.py) rejects absent models and conflicting recognised advertisements.
Use Reconfigure to correct a mismatched model.
The tests check that failed setup retains data and options.
H6102 restores `h6102_app_firmware`, `h6102_app_hardware` and `h6102_pact` from the
[release flow](https://github.com/teh-hippo/ha-govee-led-ble/blob/v7.41.0/custom_components/ha_govee_led_ble/config_flow.py).
Fresh replies and advertisements replace configured values.  Before firmware 1.01.20 the effective hardware is
1.00.00.  Before 1.03.01, editing music preserves the extra byte from the lamp rather than displaying a sensitivity
slider.  Spectrum and Rolling also retain the last reported RGB unless a new colour is chosen.
On protocol 1, a saved palette upload starts with
the effect's number before firmware 1.03.01 and with `FE` from 1.03.01.
On H6102, H6125 and H6127, catalogue selection requires firmware 1.06.00 and hardware 1.00.03 or later
for format 1 scenes such as Universe B.  The reference's shared-effect check accepts hardware 1.00.02,
but that does not establish catalogue playback.  Earlier versions that support uploads can still select Universe A.
H66A0 saved grouped effects keep their layers and start the scene for their family rather than the editor's
temporary scene 2002.  Existing saved records need no conversion.

H6199 Video profiles can set whole-strip brightness (1–100) on supported firmware and Wi-Fi revisions.
Protocol 1/1 can offer this alongside zone brightness because the whole-strip value travels in the mode command.
Where brightness uses a separate register, zone controls replace that register.  Missing Wi-Fi versions leave
these controls unavailable.  Profiles that omit brightness keep the reported mode value.

H6199 reads white balance during recovery even when the editor cannot change it.
On H6199 protocol 1/1, white balance is read-only where available.
Remove `white_balance_position` from saved Video profiles before applying them on that protocol.

H6117 uses a 6–254 brightness register on 1.x hardware and percentages otherwise, including when the hardware version is unknown.
Below hardware 1.00.02, H6117 supports up to eight colours and offers Mixed palettes from firmware 1.02.03.
Below hardware 1.00.02, every H6117 controller offers only its own music, palettes and scenes, without Paint or layer templates.
From hardware 1.00.02, a name-chosen H6117 offers the device page's basic and mix palettes over A1 and no music, and a listed ID offers the editors that ID selects.
H6102, H6125, H6127 (from firmware 1.03.01) and H6117 (hardware 1.00.02 on) without a protocol ID now read power alone, every two seconds, and the mode after power changes.  Brightness, colour and section writes are confirmed by acknowledgement, and section colours are no longer read.
Without a protocol ID, their scene, palette, Paint and music writes are confirmed by the lamp's acknowledgement, with no mode read-back.
H6127 without a protocol ID from firmware 1.03.01 sizes Paint from any light count the lamp reports unasked.  A colour count, position count or position past 255 is sent as its remainder after 256, as the app does.  Below firmware 1.03.01, Paint keeps 50 lights, since that page never reads the reported count.  A sketch that needs more than 255 Bluetooth frames is now sent, numbered as the app numbers it, instead of being refused.
Colour, white and section writes are confirmed without reading the mode back.  When an effect was running, it shows as off once the write is confirmed.
A colour temperature restored from a save made before the command temperature was stored separately is read as the displayed temperature, so a translated lamp such as H6072 may show a slightly different Kelvin after its first restart.
H6006, H6008, H600A, H600B, H601C, H6138, H6139, H613B to H613E, H6181, H6182 and H6195 confirm colour and white writes by the lamp's acknowledgement.
From hardware 1.00.02 H6117 waits 120 ms before each scene write on hardware 1.x or 2.01.
On hardware 1.x it waits 120 ms before each Paint and layered effect write.
On protocol 1/x, H6117 offers uploaded music on any firmware.
On hardware 1.x it waits 300 ms before each uploaded music write on protocol 1/x.
It sends authored layered effects with brightness algorithm 1 where it offers section brightness.
H6117 accepts scene uploads from firmware 1.04.00 on hardware 1.00.02 or later.
Format 1 scenes such as Green Reign and Awaken C also require firmware 1.06.00.
H6117 offers Gradual on the Colour screen from hardware 1.00.02 or firmware 1.03.18.  Either threshold suffices.
Earlier hardware skips the Gradual query during connection and recovery, even when firmware enables the switch.
On H6117 protocol 3/1 from hardware 1.00.02, power memory accepts changes but cannot be read back.
H612A reads every section after calibration without changing the logical segment count.
When H612A reports lights but no sections on its outputs, it reads one section, as the app does.  With no light count it reads ten.
On strips cut to one light, Piano Keys offers one key and starts at none.
Below firmware 1.03.01, H6102 ignores reports it sends unasked, as the app does, and reads its state only from replies.
H6102 offers the **Current limit** switch from firmware 1.01.20 on hardware 1.00.02 or later.
When H612A reports its first output count one byte late, it is read from the next byte, as the app does.
Version 8 uses the configured model and `effect_categories`, not the entry title or `effect_families`.

### Current saved effects

The [scene selection test](../tests/models/test_release_upgrade.py) uses a current H617A library.
On the fake lamp `Sunrise`, `Scene: Sunrise`,
`Sunrise [Scene]` and the saved copy `Morning [Scene, Saved]` produce the same writes.
`Morning [Scene, Built-in]` selects a different effect.  Bare `Morning` fails in this collision;
use the qualified name shown in the light's effect list.

On protocol 10/1, Paint addresses 15, 30, 30 and 45 physical lights on H617A, H617C, H617E and H617F respectively.
These four strips, H618A and H619A no longer use number 800 for Paint or 24 for palettes.
H6099 Paint addresses 50 physical lights rather than 14 sections.

## The byte baseline

The [historical replay](../tools/rebuild_baseline/README.md) covers recorded identities as part of `make check`.
Before waiving a difference, settle that identity's [fundamentals](evidence.md#identity-fundamentals).  Fix implementation mistakes.  Document proven
historical disagreements in [`KNOWN_FAILURES`](../tools/rebuild_baseline/expectations/) with a specific reason.
Only one exception may match a graded record.  Use `=` for an exact label or command: `=brightness.1`
does not also match `brightness.100`.  Split overlapping firmware ranges rather than relying on rule order.
Obtain approval for `UNGRADED`.  Never exempt a case just to pass a test.
Keep the baseline until equivalent protection has been demonstrated and its removal explicitly agreed.

Known baseline limits:

- The replay grades commands, not replies.  The [reply tests](../tests/models/test_replies.py) check mode identities
  separately, including combined status.  They do not establish that the expected mode is correct.
  A command and its reply need not have the same layout.
- No historical identity retained its Bluetooth name, so replay cannot grade name-based selection; model tests
  cover each name form.
- Where a complete recorded pair is supplied to the resolver but reference admission refuses it,
  [`REFUSED_IDENTITIES`](../tools/rebuild_baseline/expectations/) grades the identity refusal before byte replay.
  Keep the name-chosen controller's byte records and test the admissible names separately.

- The baseline keeps its recorded labels (`baseline.json` "revisions": version labels such as `fw1.06.00-hw1.00.02`, and `pact…`);
  `tests/models/test_baseline.py` maps each to an identity from its recorded context.
- [The inventory](../tools/rebuild_baseline/identities.py) pins the historical commit, SKUs, revision labels and
  identity inputs, including models not yet registered.  Missing expected records are a coverage defect.
  Replay applies to registered historical models only.  For a genuinely new SKU, record release tag and branch
  history checks in [`NEW_MODELS`](../tests/models/test_baseline.py), with [independently reviewed](review.md)
  reference evidence, expected success frames and a specific refusal.  Never derive expectations from runtime output.
- Recorded identities without a listed ID, such as H60A6 on 2/1, are expected to be refused.
  Protocol-ID-only records still wait for firmware and hardware.
- H6199 camera controls cover every identity whose command language is known; master offered them on one qualified
  identity.

## What an upgrade touches

Exercise these paths on upgrade, not just on a clean install:

1. **Entity unique IDs:** keep the lower-case Bluetooth address without colons and the translation keys used for
   number IDs. A part's light uses `{addr}_{key}` and retains its hidden `{addr}_{key}_enabled` switch.
   H7020 and H705A retain the `{addr}_configured_strings` select; H7029 adds `{addr}_bulb_count`.  H705A retains `{addr}_refresh_installation`
   on protocol 1/1. Unexpected ID changes create `_2` entities and break automations.
2. **Effect names:** the `effect_list` labels, scene and music aliases and reserved names that automations call.
3. **Storage versions:** check exact versions, UUID and entry-ID keying.  Unsupported stores must remain untouched.
4. **DreamView claims:** members the earlier release disabled stay disabled; nothing touches private HA stores.
5. **Config-entry semantics:** the entry version, explicit model, H6102's identity keys and refusal of conflicting advertisements.
6. **Restore state:** brightness, colour and segments must restore on the first boot after upgrade.
7. **Panel path:** `ha-govee-led-ble/editor/<entry_id>` for bookmarks and the device page link.

Start with [contract tests](../tests/contract/).  Record any untested upgrade scenario as a gap.
