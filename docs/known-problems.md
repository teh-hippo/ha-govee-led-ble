# Known problems

For changes to existing installations, see [upgrade compatibility](compatibility.md).

## Unbuilt features and known defects

- **H60B0:** Studio cannot edit Family 8, advanced ripple or bottom colour-temperature layers on protocol 1/3.
- **H60A6:** Studio cannot author multi-part effects.  Multi-layer Paint and point-group DIY require native content.
- **H70B1:** Studio supports a single curtain.  Joining or separating curtains is a network service that Home Assistant does not offer.
  The lamp holds at most 97 frames in a drawing.  Reduce the number of colours or layers in a longer drawing.
- **H6020 and H6022:** Drawings are not interchangeable.  Studio previews frame order and timing, not motion effects.
  File import is unavailable.
- **H6008:** Home Assistant cannot start music.
- **H1A42:** Illumination and White Light are offered as in the reference, but an owner's lamp on
  firmware 1.01.07 refused both ([#769](https://github.com/teh-hippo/ha-govee-led-ble/issues/769)).
- **H61E5:** Individual segments do not support Kelvin control.  Use RGB instead.
- **H6093:** Initialisation replaces the current appearance.  Protocols 1/2 and 2/1 do not report their appearance,
  so **Stars** and **Aurora** edits change the last look edited in Home Assistant.  Before any, that is green and blue
  aurora with flickering, moving stars.  Initialisation does not change it.
  Changes made elsewhere are not seen.
- **White balance:** Home Assistant cannot reset the gains to the lamp's defaults.

## Brightness and segment controls

- **H60A1:** Home Assistant requests panel brightness on connection, but a physical reply is unconfirmed.  Individual segment brightness is unavailable: an owner's lamp accepted the command without dimming.
- **Invalid installed length:** If the lamp reports zero or fewer lights, Home Assistant uses the model's normal count.
  Segment controls may not match the strip.
- **H6125:** Before firmware 1.03.01 or when firmware is unknown, only protocol 10/3 reads back segment colours.
  Other controllers cannot recover a palette changed outside Home Assistant.
- **H6046 and H6053:** When bar power states are ambiguous, both bars appear off and Home Assistant cannot switch one independently.

## Effect recovery

- **Scene and music settings:** An effect name alone cannot restore speed, sensitivity or colour.
  On H6072, H6076, H607C and H60B2, an externally started preset may be identifiable without its settings.
- **H60B0:** Without the original colour selection, Home Assistant cannot always distinguish RGB white from a colour temperature.
- **H60B2:** If Home Assistant starts during an effect and the original white temperature is missing, **Effect Off** restores the tint as RGB.
- **H6046 and H6053:** **Effect Off** skips segment brightness values above 100%.
- **H6181:** A white report without a temperature cannot restore the exact colour.
- **H6076, H61E5 and H617A:** Some scenes lack speed controls because applying the default would change the effect.

## Device and connection limits

- **DreamView:** Home Assistant can manage existing groups but cannot create, clear or delete them.
  Hold mode can prevent DreamView from connecting to a member.  Release the member's Bluetooth connection first.
- **H6195:** Only one Bluetooth connection is available.  Close the other connection if Home Assistant cannot connect.
- **H6159 and H6182:** Features that require a firmware version stay unavailable until the lamp reports it.
- **Large uploads:** An acknowledgement arriving more than six seconds after the last packet can cause the upload to fail.
- **Segment reads:** A lamp that returns the wrong page number can cause the read to time out.
- **Four-zone video:** Partial changes require all current settings.  Avoid changing the lamp from another controller while applying an update.
- **Picture and capture video:** If the current picture or softness is unknown or invalid, select all settings together.
