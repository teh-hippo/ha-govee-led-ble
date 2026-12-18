# Govee LED BLE for Home Assistant

> [!WARNING]
> **Before upgrading to 9.0.0 or its release candidates:** you need Home Assistant 2026.11 or newer.
> Take a full backup, record important custom effects and check your automations.
> Some actions have been removed and some effects may need recreating.
> Read the [migration and breaking changes guide](docs/compatibility.md#open-upgrade-gaps) first.

[![HACS][hacs-badge]][hacs-url]
[![GitHub Release][release-badge]][release-url]
[![Validate][validate-badge]][validate-url]
[![Home Assistant][ha-badge]][ha-url]

**Govee LED BLE** gives Home Assistant local control of supported Govee lights over Bluetooth Low Energy (BLE).
Connect directly or through an ESPHome Bluetooth proxy, and create custom effects with **Effect Studio**.

## Device support

This table describes the code in this checkout.  For an installed version, check the README at its [release tag][release-url].
The 9.0 rebuild brought existing models into support without requiring new hardware confirmations.  Not every revision has been tested.
New models start as Experimental.  Share everyday-use confirmations on the linked request.
[Report a bug](https://github.com/teh-hippo/ha-govee-led-ble/issues/new?template=bug-report.yml) for any listed model or shared problem.
[Request a model](https://github.com/teh-hippo/ha-govee-led-ble/issues/new?template=model-support.yml) if yours is missing.

| Model | Status |
| --- | --- |
| **H1771** | ✅ Supported |
| **H1A42** | ✅ Supported |
| **H1A43** | ✅ Supported |
| **H1AB2** | ✅ Supported |
| **H6006** | [🚧 Experimental](https://github.com/teh-hippo/ha-govee-led-ble/issues/869) |
| **H600A** | ✅ Supported |
| **H600B** | [🚧 Experimental](https://github.com/teh-hippo/ha-govee-led-ble/issues/881) |
| **H601C** | ✅ Supported |
| **H6020** | ✅ Supported |
| **H6022** | ✅ Supported |
| **H6042** | [🚧 Experimental](https://github.com/teh-hippo/ha-govee-led-ble/issues/866) |
| **H6046** | ✅ Supported |
| **H6053** | ✅ Supported |
| **H6072** | ✅ Supported |
| **H6076** | ✅ Supported |
| **H607C** | ✅ Supported |
| **H605C** | ✅ Supported |
| **H6093** | ✅ Supported |
| **H6097** | ✅ Supported |
| **H6099** | ✅ Supported |
| **H60A1** | ✅ Supported |
| **H60A6** | ✅ Supported |
| **H60B0** | ✅ Supported |
| **H60B2** | ✅ Supported |
| **H6102** | ✅ Supported |
| **H6117** | ✅ Supported |
| **H6125** | ✅ Supported |
| **H6127** | ✅ Supported |
| **H612A** | ✅ Supported |
| **H6138** | ✅ Supported |
| **H6139** | ✅ Supported |
| **H613B** | [🚧 Experimental](https://github.com/teh-hippo/ha-govee-led-ble/issues/858) |
| **H6144** | [🚧 Experimental](https://github.com/teh-hippo/ha-govee-led-ble/issues/870) |
| **H6159** | ✅ Supported |
| **H6179** | ✅ Supported |
| **H617A** | ✅ Supported |
| **H617C** | ✅ Supported |
| **H617E** | ✅ Supported |
| **H617F** | ✅ Supported |
| **H6181** | ✅ Supported |
| **H6182** | ✅ Supported |
| **H618A** | ✅ Supported |
| **H6195** | [🚧 Experimental](https://github.com/teh-hippo/ha-govee-led-ble/issues/855) |
| **H6199** | ✅ Supported |
| **H619A** | ✅ Supported |
| **H61E5** | ✅ Supported |
| **H61F5** | ✅ Supported |
| **H66A0** | ✅ Supported |
| **H70C2** | ✅ Supported |
| **H7020** | ✅ Supported |
| **H7025** | ✅ Supported |
| **H7029** | ✅ Supported |
| **H7046** | [🚧 Experimental](https://github.com/teh-hippo/ha-govee-led-ble/issues/851) |
| **H705A** | ✅ Supported |
| **H70B1** | [🚧 Experimental](https://github.com/teh-hippo/ha-govee-led-ble/issues/846) |
| **H8604** | ✅ Supported |

To request another model or suggest a device-specific fix, see [CONTRIBUTING.md](CONTRIBUTING.md).

## Effect Studio

Effect Studio is a Home Assistant sidebar panel showing your device's available effect controls.
The H6006 is a single E27 Smart LED Bulb with dimming, RGB colour, 2700–6500 K white, built-in scenes and custom whole-bulb palette effects.
On H6006 and H600A, choose **Single** to animate the whole bulb with Fade, Jumping, Blinking or Breathe, or **Multi** to mix styles.
On H60A6, choose **Spatial** for Flow, Diffuse, Gather, Scanning, Breathe, Gradient Block or Fade.
Choose **Paint** instead to colour individual positions.  H60B0 offers fades for the whole light or top and the side, depending on its controller.
Explore built-in scenes, create effects with colours and layers, tune music and camera/video settings, and preview changes live before saving.
Where Dyeing is available, choose the direction and set **Line width** to Narrow, Medium (default) or Wide.
For **Bulb groups**, select bulbs by number and choose an effect for each group.  Selecting a bulb in another group moves it there.
On H7046, numbered palettes offer preset variations.  Choose **Twinkle** to set a background colour and synchronise the bulbs.
The group picker lists only effects available on selected bulbs.
On H7046 controllers with protocol 1/2 or 1/3, **Drawing** lets you paint the 55 lights inside a bulb and combine up to three layers or animation frames.
The H6195 Smart Multicolour Strip Light controls both 10 m RGB strips together, including white tones from 2000 to 9000 K.
Its whole-light palette editor, also used on H6159, offers Fade, Jumping and Blinking, separately or combined.
Use the light's effect list for scenes and onboard music available on your controller.
H6195 also offers a hidden **Power-on behaviour** entity to choose the previous state, on or off after power returns.
The lamp acknowledges changes to this setting but the integration cannot read it back.
Studio follows Home Assistant permissions for each light.
Read permission allows viewing; control permission also allows Apply and Live preview.
Shared library and default changes remain administrator-only.

Live preview runs only while the light is on.
Turning Live off stops previewing and leaves both the light and draft as they are.
If Studio can recover the original appearance, Cancel restores it without changing power or discarding the draft.
Leaving the editor does not restore the light.
A successful Apply or newer light command takes precedence, and Studio reports a failed restore if the light does not confirm it.
**Effect off** restores a known static appearance only when the light accepts a static colour command.
After Studio applies an unsaved effect, the light shows **Custom** if its report matches the confirmed application and no listed native effect names it.
An uploaded template's selector alone does not identify its contents.
Saved effects that require permission to overwrite a DIY slot also show **Custom** while their confirmed application matches.
Their names stay out of the light's effect list because selecting a name cannot grant overwrite permission.
See [known limits](docs/known-problems.md) for what the light cannot report.

On H6093, **Initialise projector** turns projection on at full brightness and replaces the appearance with blue aurora and stars.  It never runs automatically.
Do not automate it after a restart.  On protocol 1/1, individual Stars and Aurora edits read the current appearance from the lamp.
On 1/2 and 2/1, use a scene or a complete saved projection instead.  Initialising the lamp does not enable individual edits on those revisions.
On protocol 1/1, turn projection on in native appearance mode to edit the stars and aurora independently.
Later protocols do not report a complete appearance.  Selecting a local sound starts it; playback and speaker volume are separate controls.

On H6097, setting a segment's brightness changes its whole group: 1–3, 4–7, 8–10 or 11–14.  Colour and colour temperature remain individually selectable.

H6144 is a two-strip RGBIC light with two 5 m strips, 50 lights and 15 colour sections.
It offers power, brightness, RGB colour, colour temperature, scenes, music and section colour controls.
Section brightness and Paint become available at firmware 1.06.00 with hardware 1.00.01 or later on Telink controllers; protocol 2/1 also offers them.

On H60A6, the ring supports colour and colour temperature on its segments on supported firmware, hardware and Bluetooth protocol combinations; brightness applies to the whole lamp.
Home Assistant still shows a brightness slider on colour-only part lights because every colour mode includes one; an unsupported part-brightness request raises an explicit error instead of pretending to dim that part.

On segmented lights, choose **Canvas** to set a colour for each segment and save the full layout.
New canvases and **Clear all** set every segment Off (black), so you can paint only the segments you want lit.
Recall a saved canvas with Studio **Apply**, the light's **Effect** list, or the `ha_govee_led_ble.apply_custom_effect` service.
It sets static segment colours rather than starting an animation.

On H6020, H6022 and H70B1, **Draw on grid** and **Canvas layers and frames** open the same drawing editor.
Choose **Canvas** to show layers together or **Animation** to play frames in sequence.
New layers start blank.  **Clear layer** removes only that layer's paint, leaving the shared background and other layers intact.
H6020 also offers background and foreground layers around a sequence, and Spatial motions with adjustable patterns.

On a single H70B1 curtain, draw on a 20 × 26 grid with up to five layers or frames.
**Default frame duration** sets the time for new frames.  Use **Apply to all frames** to change existing timings too.
Each frame starts at 0.5 seconds unless you change the default.  **Effect Speed** controls movement or flashing
within a frame, not the time before the next frame.  Choose **Still** for no movement.
**Play** previews frame order and timing locally, without simulating movement or brightness or writing to the light.

On H6093, choose a projection preset under **Effects**, or open **Advanced** to control Stars and Aurora
independently.  Saved projections are separate from the projector's first-use initialisation.
Matrix drawings, Spatial motions and projections require a confirmed DIY slot (1–240) when applied.
Choosing a slot can replace its previous effect.  Saving to the Studio library alone does not write to the light.

![Effect Studio custom effect editor](docs/images/effect-studio-effects.png)

![Effect Studio scene browser](docs/images/effect-studio-scenes.png)

## Installation

Enable [Bluetooth](https://www.home-assistant.io/integrations/bluetooth/) in Home Assistant.
Use a local adapter or a proxy that supports active connections.
Power the light and disconnect other controllers if they are holding its Bluetooth connection.

### HACS (recommended)

HACS is the [Home Assistant Community Store][hacs-url].

[![Open your Home Assistant instance and open a repository inside the Home Assistant Community Store.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=teh-hippo&repository=ha-govee-led-ble&category=integration)

1. Open **HACS** in Home Assistant and search for **Govee LED BLE**.
2. Download **Govee LED BLE** and restart Home Assistant.
3. Supported lights are discovered automatically over Bluetooth, or can be added via **Settings → Devices & Services → Add Integration → Govee LED BLE**.

### Manual

Download `ha_govee_led_ble.zip` from the [latest GitHub release][release-url], extract it into `config/custom_components/ha_govee_led_ble/`, and restart Home Assistant.

### Setup and options

Confirm the discovered model or enter the light's Bluetooth address and exact model from the device label.
Only models in [Device support](#device-support) are supported.  Experimental models show a confirmation notice.
Where offered, **Register Effect Studio panel** adds one shared sidebar panel while any enabled light requests it.
Hide it just for yourself in your Home Assistant profile.

Open **Settings → Devices & services → Govee LED BLE → Configure** to change a light's options.

- **Release** (default) disconnects after use and polls every 30 seconds.  **Hold** normally polls every two seconds
  and can prevent another controller connecting.  Not every poll reads every setting.
  A reconnect reads the light's state; some external changes are only visible after that read.
- Choose the available effect categories for Studio and the light's picker.
  **Prefix effects** adds the category to names.  Update automations that use those names.
  **Always include my custom effects** keeps compatible saved items visible regardless of category, not effects that require overwrite permission.
- **Show experimental feedback notice** controls the notice for everyone using this light.

Use **Reconfigure** to correct the model.  Changing model removes model-specific effect options.
To remove a light, open its entry's menu under **Devices & services**, choose **Delete** and confirm.
Remove each entry before uninstalling the integration in HACS or removing its manual installation and restarting Home Assistant.

### Automation actions

Target the light entity.  For example, to mark the first two segments on a compatible strip:

```yaml
action: ha_govee_led_ble.set_segment_color
target:
  entity_id: light.desk_strip
data:
  segments: ["1", "2"]
  color: [255, 160, 40]
```

In **Developer tools → Actions**, search for `ha_govee_led_ble` to see the [action fields](custom_components/ha_govee_led_ble/services.yaml).
Available controls depend on the model and firmware.

- `paint_segments` sets several colour groups together.  `set_segment_color_temp` sets kelvin and `set_segment_brightness` sets a percentage.
- `swap_light_bars` exchanges the two bars on supported pairs.  Running it twice reverses the swap.
- H6042 has five colour sections.  Use **Gradual** to blend neighbouring sections.
  In Studio, choose a music mode to edit its palette and heavy bass.  Rhythm also offers dynamic and soft styles.
- On H6042, target the main light with `ha_govee_led_ble.set_logo` to change the logo effect independently.
  Supply both `color: [255, 80, 0]` and `brightness: 40` (1–100%) for a custom logo, or omit both for automatic mode.
  Automatic mode follows the bar's lighting effect.  The **Logo** sensor shows `auto` or `custom`, with `rgb_color` and `brightness_pct` attributes in custom mode.
- `apply_custom_effect` recalls a saved effect by `effect` or `effect_id`.  For a numbered slot, supply `diy_destination`
  and `overwrite_confirmed: true` only if you intend to replace the existing contents.
- For an existing DreamView group, `set_dreamview_switch`, `set_dreamview_saturation`, `set_dreamview_video_settings`
  and `set_dreamview_sound_effects` control the group.  Use `set_dreamview_same_brightness` to link brightness,
  `set_dreamview_member_brightness` to adjust one member and `set_dreamview_member_connect` to connect or disconnect it.

## Troubleshooting a failed command

Download the integration diagnostics before reloading the entry.  `coordinator.runtime_trace` keeps recent events in memory, not across reloads.
Record the action, integration version, time and what the lamp actually did.  For scenes, distinguish a built-in scene from an uploaded scene if known.

For a planned capture, [enable integration debug logging](https://www.home-assistant.io/docs/configuration/troubleshooting/#debug-logs-and-diagnostics) before the action.
Download diagnostics while logging is enabled, then disable it and save the log.  Review both files for private information before sharing.
Debug mode includes exact bytes only for selected non-sensitive replies.  A missing reply in the trace does not prove the lamp never sent one.
Match events by operation and connection.  `write_return` means the Bluetooth call returned, not that the lamp accepted the command.
Do not repeat an uncertain write just to capture a log.

## Development

Run `make bootstrap`, then follow the [contributor guidance](CONTRIBUTING.md#development) for prerequisites, build, test and acceptance steps.

## License

MIT

[hacs-badge]: https://img.shields.io/badge/HACS-Default-41BDF5.svg
[hacs-url]: https://github.com/hacs/integration
[release-badge]: https://img.shields.io/github/v/release/teh-hippo/ha-govee-led-ble
[release-url]: https://github.com/teh-hippo/ha-govee-led-ble/releases
[validate-badge]: https://img.shields.io/github/actions/workflow/status/teh-hippo/ha-govee-led-ble/validate.yml?branch=master&label=master%20validation
[validate-url]: https://github.com/teh-hippo/ha-govee-led-ble/actions/workflows/validate.yml
[ha-badge]: https://img.shields.io/badge/HA-2026.11%2B-blue.svg
[ha-url]: https://www.home-assistant.io
