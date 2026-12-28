# Govee LED BLE for Home Assistant

> [!WARNING]
> **Before upgrading to 10.0.0 or its release candidates:** you need Home Assistant 2026.11 or newer.
> Take a full backup, record important custom effects and check your automations.
> Some actions have been removed and some effects may need recreating.
> Read the [migration and breaking changes guide](docs/compatibility.md#open-upgrade-gaps) first.

[![Marketplace][marketplace-badge]][marketplace-url]
[![Marketplace installs][installs-badge]][installs-url]
[![GitHub Release][release-badge]][release-url]
[![Validate][validate-badge]][validate-url]
[![Home Assistant][ha-badge]][ha-url]

**Govee LED BLE** gives Home Assistant local control of supported Govee lights over Bluetooth Low Energy (BLE).
Connect directly or through an ESPHome Bluetooth proxy, and create custom effects with **Effect Studio**.

[![Open your Home Assistant instance and open this repository in the Marketplace.][marketplace-button]][marketplace-redirect]
[![Open your Home Assistant instance and start setting up Govee LED BLE.][config-flow-button]][config-flow-redirect]

## Effect Studio

Effect Studio is a sidebar panel for designing your lights' effects, with live preview on the lamp before you save.

- Browse built-in scenes and effects, then tune their colours, speed and layers.
- Build multi-layered effects, paint individual segments or lights, and save static **Canvas** layouts.
- Draw on grid lights, animate frames, run a scene on each group of lights, or design star projections.
- Tune music and camera/video settings where your light supports them.
- Recall saved effects from Studio, the light's **Effect** list or an automation action.

![Effect Studio editing the layers, colours and applied area of the Aurora scene on an H618A strip](docs/images/effect-studio-scene-editor.png)

| Paint a static Canvas | Tune video sync on a TV backlight |
| --- | --- |
| ![Effect Studio painting 15 strip segments in five colours](docs/images/effect-studio-canvas.png) | ![Effect Studio video settings for the Movie mode on an H6199 TV backlight](docs/images/effect-studio-video.png) |

Studio shows only the controls your model and firmware support.
Read the [Effect Studio guide](docs/effect-studio.md) for permissions, preview behaviour and model-specific editors.

## Device support

This list describes the code in this checkout.  For an installed version, check the README at its [release tag][release-url].
The 10.0 rebuild brought existing models into support without requiring new hardware confirmations.  Not every revision has been tested.
[Report a bug](https://github.com/teh-hippo/ha-govee-led-ble/issues/new?template=bug-report.yml) for any listed model or shared problem.
[Request a model](https://github.com/teh-hippo/ha-govee-led-ble/issues/new?template=model-support.yml) if yours is missing, or see [CONTRIBUTING.md](CONTRIBUTING.md).

| Type | Models |
| --- | --- |
| Strip lights | **H1A42**, **H1A43**, **H1AB2**, **H6117**, **H6125**, **H6127**, **H612A**, **H6138**, **H6139**, **H613B**, **H613C**, **H613D**, **H613E**, **H6144**, **H6159**, **H617A**, **H617C**, **H617E**, **H617F**, **H618A**, **H6195**, **H619A**, **H61E5**, **H61F5** |
| TV backlights, light bars and sync boxes | **H6042**, **H6046**, **H6053**, **H605C**, **H6097**, **H6099**, **H6102**, **H6179**, **H6181**, **H6182**, **H6199**, **H66A0**, **H8604** |
| Lamps, ceiling lights and projectors | **H1771**, **H601C**, **H6020**, **H6022**, **H6072**, **H6076**, **H607C**, **H6093**, **H60A1**, **H60A4**, **H60A6**, **H60B0**, **H60B2** |
| Bulbs | **H6006**, **H6008**, **H600A**, **H600B** |
| String, curtain and outdoor lights | **H7020**, **H7025**, **H7029**, **H7046**, **H705A**, **H705F**, **H70B1**, **H70C2** |

## Installation

Enable [Bluetooth](https://www.home-assistant.io/integrations/bluetooth/) in Home Assistant.
Use a local adapter or a proxy that supports active connections.
Power the light and disconnect other controllers if they are holding its Bluetooth connection.

### Marketplace (recommended)

The [Marketplace][marketplace-url] is built into Home Assistant 2026.11 and later, and replaces HACS.

1. Go to **Settings → Marketplace**, search for **Govee LED BLE** and select **Install**, or use the button above.
2. Restart Home Assistant if the Marketplace asks you to.
3. Supported lights are discovered automatically over Bluetooth, or can be added via **Settings → Devices & services → Add integration → Govee LED BLE**.

Updates appear under **Settings → Updates**.  To try release candidates, open the repository's device under **Settings → Devices & services → Marketplace**, enable its **Pre-release** entity, then turn it on.

### Manual

Download `ha_govee_led_ble.zip` from the [latest GitHub release][release-url], extract it into `config/custom_components/ha_govee_led_ble/`, and restart Home Assistant.

### Setup and options

Confirm the discovered model or enter the light's Bluetooth address and exact model from the device label.
Only models in [Device support](#device-support) are supported.
Automatic discovery ignores unrecognised or incomplete Bluetooth names.
If a supported light is not discovered, you can still enter its address and model manually.
The H6008 must be in Bluetooth range and advertising a supported protocol ID, even when entered manually.
Where offered, **Register Effect Studio panel** adds one shared sidebar panel while any enabled light requests it.
Hide it just for yourself in your Home Assistant profile.

Open **Settings → Devices & services → Govee LED BLE → Configure** to change a light's options.

- **Release** (default) disconnects after use and polls every 30 seconds.  **Hold** normally polls every two seconds
  and can prevent another controller connecting.  Not every poll reads every setting.
  A reconnect reads the light's state; some external changes are only visible after that read.
- Choose the available effect categories for Studio and the light's picker.
  **Prefix effects** adds the category to names.  Update automations that use those names.
  **Always include my custom effects** keeps compatible saved items visible regardless of category.

Use **Reconfigure** to correct the model.  Changing model removes model-specific effect options.
To remove a light, open its entry's menu under **Devices & services**, choose **Delete** and confirm.
To uninstall, open **Govee LED BLE** in the Marketplace and choose **Uninstall**; **Delete and uninstall** removes any remaining lights first.
For a manual installation, delete each light, remove the folder and restart Home Assistant.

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
  On H60A6, the panel slider adjusts the whole lamp.  With protocols 1/2, 1/3 and 1/4, use `set_segment_brightness`
  with section 13 for the panel alone or sections 1–12 for the ring.
- `swap_light_bars` exchanges the two bars on supported pairs.  Running it twice reverses the swap.
- H6042 has five colour sections.  Use **Gradual** to blend neighbouring sections.
  In Studio, choose a music mode to edit its palette and heavy bass.  Rhythm also offers dynamic and soft styles.
- On H6042, target the main light with `ha_govee_led_ble.set_logo` to change the logo effect independently.
  Supply both `color: [255, 80, 0]` and `brightness: 40` (1–100%) for a custom logo, or omit both for automatic mode.
  Automatic mode follows the bar's lighting effect.  The **Logo** sensor shows `auto` or `custom`, with `rgb_color` and `brightness_pct` attributes in custom mode.
- On H607C and H6022, `start_breathing` plays a `relaxing`, `balance`, `focus` or `quick` programme and can choose
  `inhale_color`, `hold_color`, `exhale_color` and, for `balance`, `second_hold_color`, along with `duration` (1–60 minutes), `brightness` (20–100%) and `light_off`.
- On H70C2 with firmware 1.00.10 or later, `start_game` starts `game: sound_wave` or `game: clap` at `sensitivity` 0–99 (default 50).
  The sound wave game takes `level` 1–7 (default 2).
  The clap game takes `display: cycle` (default) or `display: action` at `difficulty` `low` (default), `medium` or `high`.
  In the action display, `start_game_round` starts a five-minute round and `stop_game_round` ends it early.
  The **Game** sensor shows the game the lamp last reported and its settings, and **Game result** shows whether the last round was won.
- `apply_custom_effect` recalls a saved effect by `effect` or `effect_id`.  Each effect uses its own number on the light;
  `diy_destination` is optional and overrides it.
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

## Troubleshooting setup

If Home Assistant reports an unsupported Bluetooth protocol ID, adding the light by address will not bypass the check.
If it says the ID has not been received, move an adapter or proxy closer and check that it is not set to passive scanning.
H6181 and H6182 accept a name that chooses the controller, or a `GBK_` name with a [listed protocol ID](docs/compatibility.md#breaking-changes).

If setup is retrying, download the integration diagnostics before reloading or removing the entry.  They include the recent connection trace and the setup failure reason.
For a manual add that did not create an entry, enable integration debug logging before trying again, then save the Home Assistant log.
Include the Home Assistant and integration versions and the approximate time of the attempt.  Disable debug logging after the capture.
Review diagnostics and logs for private details before sharing them.

## Development

See the [contributor guidance](CONTRIBUTING.md#development) for setup, builds and checks.

## License

[MIT](LICENSE)

[marketplace-badge]: https://img.shields.io/badge/Marketplace-Default-41BDF5.svg?logo=homeassistant
[marketplace-url]: https://www.home-assistant.io/integrations/marketplace
[marketplace-button]: https://my.home-assistant.io/badges/marketplace_repository.svg
[marketplace-redirect]: https://my.home-assistant.io/redirect/marketplace_repository/?owner=teh-hippo&repository=ha-govee-led-ble&category=integration
[installs-badge]: https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fanalytics.home-assistant.io%2Fcustom_integrations.json&query=%24.ha_govee_led_ble.total&label=Marketplace%20installs&color=41BDF5&cacheSeconds=15600
[installs-url]: https://analytics.home-assistant.io/
[config-flow-button]: https://my.home-assistant.io/badges/config_flow_start.svg
[config-flow-redirect]: https://my.home-assistant.io/redirect/config_flow_start/?domain=ha_govee_led_ble
[release-badge]: https://img.shields.io/github/v/release/teh-hippo/ha-govee-led-ble
[release-url]: https://github.com/teh-hippo/ha-govee-led-ble/releases
[validate-badge]: https://img.shields.io/github/actions/workflow/status/teh-hippo/ha-govee-led-ble/validate.yml?branch=master&label=master%20validation
[validate-url]: https://github.com/teh-hippo/ha-govee-led-ble/actions/workflows/validate.yml
[ha-badge]: https://img.shields.io/badge/HA-2026.11%2B-blue.svg
[ha-url]: https://www.home-assistant.io
