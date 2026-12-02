---
name: Bug report
about: Report a problem with one Supported Govee model or a shared integration bug
labels: []
---

Report one exact SKU per issue (for example `H60B2`).
Open a separate issue for each affected model, even if several models show similar symptoms.
Leave the SKU as `none (shared integration)` only for model-independent bugs (for example config flow, discovery or Effect Studio UI issues).

Check the [Device support table](https://github.com/teh-hippo/ha-govee-led-ble#device-support) first.
If your SKU is not listed, open a **Model support request** instead.
If your SKU is listed as **Experimental**, post candidate test results and failures on its linked support request thread, and link any separate bug report from that thread.
Keep Bluetooth addresses, serial numbers and account details private.

## Environment and device

Enter `unknown` for unavailable values and identify each version number's source.

- Exact SKU (one model, or `none (shared integration)`):
- Integration version (exact release or prerelease tag):
- Home Assistant version:
- Firmware version:
- Hardware version:
- Version source (Govee app, integration diagnostics or unknown):
- Bluetooth connection (local adapter or ESPHome proxy):

## Problem

- Starting state (power, colour/white mode, brightness, active effect):
- Steps to reproduce:
- Expected behaviour:
- Observed behaviour:
- Last known working version, if this is a regression:

## Diagnostics and logs

In Home Assistant, download diagnostics from the integration entry under **Settings > Devices & services**.
After a failure, download them promptly and attach sanitised diagnostics or debug logs here.
Review diagnostics, screenshots and logs before attaching, removing unique identifiers.
