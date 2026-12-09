---
name: Model support request
about: Request support for one Govee model (one exact SKU per issue)
labels: []
---

Request one exact SKU per issue (for example `H6XXX`).
Open a separate issue for each model, even if several models are from the same family or share behaviour.
Check the [Device support table](https://github.com/teh-hippo/ha-govee-led-ble#device-support) first: if your SKU is already listed as **Supported**, open a **Bug report** instead; if it is listed as **Experimental**, post test results on its linked support request thread.
Include the exact SKU in the title and details, and keep Bluetooth addresses, serial numbers and account details private.

## Device details

Use the device label and vendor app settings for these details.
Enter `unknown` for unavailable values and identify each version number's source.

- SKU printed on the device:
- Product name and public product/manual link:
- Firmware version:
- Hardware version:
- Version source (vendor app, integration diagnostics or unknown):
- Does the vendor app offer an update?
- Integration and Home Assistant versions, if installed:
- Bluetooth connection (local adapter or ESPHome proxy):

## Behaviour

- Controls available in the vendor app:
- Controls that already work or fail in this integration, if tested:

## Additional evidence, if available

- BLE local-name prefix without the unique suffix (for example `Govee_H6XXX_`):
- Protocol ID, if shown in diagnostics (`protocol_ids`; otherwise `unknown`):
- Sanitised integration diagnostics or debug logs:

In Home Assistant, download diagnostics from the integration entry under **Settings > Devices & services**.
After a failure, download them promptly.
Review diagnostics, screenshots and logs before attaching, removing unique identifiers.

## Testing and follow-up

Test a candidate release and report what works or fails on your device.
Support ships as Experimental first; your confirmation promotes it ([how](https://github.com/teh-hippo/ha-govee-led-ble/blob/master/CONTRIBUTING.md#support-status)).

Report the candidate and hardware/firmware versions, controls tested, visible results and untested areas here.
Include relevant state/readback, reconnect and restoration results.
