# Known problems

For changes to existing installations, see [upgrade compatibility](compatibility.md).

## Unbuilt features and known defects

- **H70B1:** Studio supports a single curtain.  Joining or separating curtains is a network service that Home Assistant does not offer.
  A drawing's upload can be at most 97 Bluetooth packets.  If one is too large, reduce its colours or layers.
- **H61E5:** Individual segments do not support Kelvin control.  Use RGB instead.
- **H6093:** Protocols 1/2 and 2/1 do not report their appearance, so changes made elsewhere are not seen.
  Edits [start from the last look edited in Home Assistant](effect-studio.md#star-light-projector-h6093).
- **H6020:** **White noise** lists only the sounds its scenes use, named after those scenes, so the names may differ from the
  lamp's own.  Any other sound playing shows as its number, such as Sound 512.
- **White balance:** Home Assistant cannot reset the gains to the lamp's defaults.

## Brightness and segment controls

- **H60A6:** On protocols 1/2, 1/3 and 1/4, Home Assistant shows a brightness slider for Back light, but using it gives an error.
  Use the [`set_segment_brightness` action](../README.md#automation-actions) instead.
- **H605C, H6097, H6099, H66A0 and H8604:** Setting a segment's brightness changes its whole group: 1–3, 4–7, 8–10 or 11–14.
  Colour is still set per segment, and so is colour temperature where the light offers it.
- **H6144:** Section brightness needs non-zero firmware and hardware versions.
  On 1.x hardware it also needs hardware 1.00.01 and firmware 1.06.00 or later.
- **No lights reported:** When H1A42, H1A43, H1AB2, H61E5, H61F5, H7046, H705A or H705F reports zero or fewer lights,
  there are no sections to colour and Paint is hidden, so a steady colour and the **Off** effect are refused.
  Power, scenes and music still work.
- **Invalid installed length:** H605C, H6099, H66A0 and H8604 use their normal count when they report zero or fewer lights, as does
  H612A at zero, so segment controls may not match the strip.
- **H6125:** Before firmware 1.03.01 or when firmware is unknown, only protocol 10/3 reads back segment colours.
  Other controllers cannot recover a palette changed outside Home Assistant.

## Effect recovery

- **Scene and music settings:** An effect name alone cannot restore speed, sensitivity or colour.
  On H6072, H6076, H607C and H60B2, an externally started preset may be identifiable without its settings.
- **H605C:** Choosing **Movie** or **Game** after a static colour resumes the last video settings Home Assistant read.
  With none read since it started, or since the firmware or hardware changed, it uses the initial settings.
  Apply a saved video profile to use specific settings.
- **H60B2:** If Home Assistant starts during an effect and the original white temperature is missing, **Effect Off** restores the tint as RGB.

## Device and connection limits

- **DreamView:** Home Assistant can manage existing groups but cannot create, clear or delete them.
  While Home Assistant is connected to a member, DreamView may be unable to connect to it.  Disable the member's entry in Home Assistant first.
- **Other controllers:** While a phone or another controller holds a lamp's Bluetooth connection, Home Assistant may be unable to connect.  Close the other connection first.
- **H6159 and H6182:** Features that require a firmware version stay unavailable until the lamp reports it.
- **Large uploads:** An upload fails if the lamp does not acknowledge it in the [time its model allows](compatibility.md).  Try again; the next request reconnects.
- **Four-zone video:** A partial change needs the lamp to report its current mode.  Avoid changing the lamp from another controller while applying an update.
- **Picture and capture video:** If the current picture or softness is unknown or invalid, select all settings together.
