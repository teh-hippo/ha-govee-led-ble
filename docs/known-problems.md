# Known problems

For changes to existing installations, see [upgrade compatibility](compatibility.md).

## Unbuilt features and known defects

- **H70B1:** Studio supports a single curtain.  Joining or separating curtains is a network service that Home Assistant does not offer.
  A drawing's upload can be at most 97 Bluetooth packets.  If one is too large, reduce its colours or layers.
- **H1A42:** Illumination and White Light can be refused on firmware 1.01.07
  ([#769](https://github.com/teh-hippo/ha-govee-led-ble/issues/769)).  We have not found the fault yet.
- **H61E5:** Individual segments do not support Kelvin control.  Use RGB instead.
- **H6093:** Protocols 1/2 and 2/1 do not report their appearance, so changes made elsewhere are not seen.
  Edits [start from the last look edited in Home Assistant](effect-studio.md#star-light-projector-h6093).
- **White balance:** Home Assistant cannot reset the gains to the lamp's defaults.

## Brightness and segment controls

- **Invalid installed length:** If the lamp reports zero or fewer lights, Home Assistant uses the model's normal count.
  Segment controls may not match the strip.
- **H6125:** Before firmware 1.03.01 or when firmware is unknown, only protocol 10/3 reads back segment colours.
  Other controllers cannot recover a palette changed outside Home Assistant.

## Effect recovery

- **Scene and music settings:** An effect name alone cannot restore speed, sensitivity or colour.
  On H6072, H6076, H607C and H60B2, an externally started preset may be identifiable without its settings.
- **H60B2:** If Home Assistant starts during an effect and the original white temperature is missing, **Effect Off** restores the tint as RGB.

## Device and connection limits

- **DreamView:** Home Assistant can manage existing groups but cannot create, clear or delete them.
  Hold mode can prevent DreamView from connecting to a member.  Release the member's Bluetooth connection first.
- **Other controllers:** While a phone or another controller holds a lamp's Bluetooth connection, Home Assistant may be unable to connect.  Close the other connection first.
- **H6159 and H6182:** Features that require a firmware version stay unavailable until the lamp reports it.
- **Large uploads:** An upload fails if the lamp takes longer than three seconds for every four packets to acknowledge it.
- **Four-zone video:** A partial change needs the lamp to report its current mode.  Avoid changing the lamp from another controller while applying an update.
- **Picture and capture video:** If the current picture or softness is unknown or invalid, select all settings together.
