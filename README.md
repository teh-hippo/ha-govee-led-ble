# Govee LED BLE for Home Assistant

[![HACS][hacs-badge]][hacs-url]
[![GitHub Release][release-badge]][release-url]
[![Validate][validate-badge]][validate-url]
[![Home Assistant][ha-badge]][ha-url]

**Govee LED BLE** gives Home Assistant local control of supported Govee lights over Bluetooth Low Energy (BLE).
Connect directly or through an ESPHome Bluetooth proxy, and create custom effects with **Effect Studio**.

## Device support

| Model | Status |
| --- | --- |
| **H600A** | ✅ Supported |
| **H601C** | ✅ Supported |
| **H6020** | [🚧 Experimental](https://github.com/teh-hippo/ha-govee-led-ble/issues/839) |
| **H6076** | ✅ Supported |
| **H60A1** | ✅ Supported |
| **H60A6** | ✅ Supported |
| **H612A** | ✅ Supported |
| **H617A** | ✅ Supported |
| **H617C** | ✅ Supported |
| **H617E** | ✅ Supported |
| **H617F** | ✅ Supported |
| **H618A** | ✅ Supported |
| **H6199** | ✅ Supported |
| **H619A** | ✅ Supported |
| **H61E5** | [🚧 Experimental](https://github.com/teh-hippo/ha-govee-led-ble/issues/731) |

To request another model or suggest a device-specific fix, see [CONTRIBUTING.md](CONTRIBUTING.md).

## Effect Studio

Effect Studio is a Home Assistant sidebar panel showing your device's available effect controls.
Explore built-in scenes, create effects with colours and layers, tune music and camera/video settings, and preview changes live before saving.
Studio follows Home Assistant permissions for each light.
Read permission allows viewing; control permission also allows Apply and Live preview.
Shared library and default changes remain administrator-only.

Live preview runs only while the light is on.
Cancel or turning Live off tries to restore the previous appearance without changing power.
If the earlier effect cannot be restarted, Studio restores the static colours when it can; if nothing can be restored, the preview stays.
A newer Apply or light command takes precedence, and Studio reports a failed restore if the light does not confirm it.
**Effect off** restores a known static appearance only when the light accepts a static colour command.
See [known limits](docs/rebuild/known-problems.md) for what the light cannot report.

On H60A6, the ring supports colour and colour temperature on its segments on supported firmware, hardware and Bluetooth protocol combinations; brightness applies to the whole lamp.
Home Assistant still shows a brightness slider on colour-only part lights because every colour mode includes one; an unsupported part-brightness request raises an explicit error instead of pretending to dim that part.

Choose **Canvas** to set a colour for each segment and save the full layout.
New canvases and **Clear all** set every segment Off (black), so you can paint only the segments you want lit.
Recall a saved canvas with Studio **Apply**, the light's **Effect** list, or the `ha_govee_led_ble.apply_custom_effect` service.
It sets static segment colours rather than starting an animation.

![Effect Studio custom effect editor](docs/images/effect-studio-effects.png)

![Effect Studio scene browser](docs/images/effect-studio-scenes.png)

## Installation

### HACS (recommended)

HACS is the [Home Assistant Community Store][hacs-url].

[![Open your Home Assistant instance and open a repository inside the Home Assistant Community Store.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=teh-hippo&repository=ha-govee-led-ble&category=integration)

1. Open **HACS** in Home Assistant and search for **Govee LED BLE**.
2. Download **Govee LED BLE** and restart Home Assistant.
3. Supported lights are discovered automatically over Bluetooth, or can be added via **Settings → Devices & Services → Add Integration → Govee LED BLE**.

### Manual

Download `ha_govee_led_ble.zip` from the [latest GitHub release][release-url], extract it into `config/custom_components/ha_govee_led_ble/`, and restart Home Assistant.

## Development

Run `make bootstrap`, then follow the [contributor guidance](CONTRIBUTING.md#development) for prerequisites, build, test and acceptance steps.

## License

MIT

[hacs-badge]: https://img.shields.io/badge/HACS-Default-41BDF5.svg
[hacs-url]: https://github.com/hacs/integration
[release-badge]: https://img.shields.io/github/v/release/teh-hippo/ha-govee-led-ble
[release-url]: https://github.com/teh-hippo/ha-govee-led-ble/releases
[validate-badge]: https://img.shields.io/github/actions/workflow/status/teh-hippo/ha-govee-led-ble/validate.yml?branch=master&label=validate
[validate-url]: https://github.com/teh-hippo/ha-govee-led-ble/actions/workflows/validate.yml
[ha-badge]: https://img.shields.io/badge/HA-2026.11%2B-blue.svg
[ha-url]: https://www.home-assistant.io
