# Known problems

For changes to existing installations, see [upgrade compatibility](compatibility.md).

## Unbuilt features and known defects

- **H1A42, H1A43, H1AB2 and H61F5:** Home Assistant reads the installed length but cannot recalibrate a cut strip.
- **H7025:** Studio cannot edit original native effect documents or adjust every palette setting, including spray spacing and streamer direction.
- **H1771:** The artwork reverses the source labels.  Use the header and colour preview to identify each position.
- **H60B0:** Studio cannot edit combined templates, Family 8, advanced ripple or bottom colour-temperature layers on protocol 1/3.
- **H60A6:** Studio cannot author multi-part effects.  Multi-layer Paint and point-group DIY require native content.
- **H70B1:** Studio supports a single curtain.  Joining or separating panels requires a network service.
  If a drawing exceeds the 97-frame upload limit, reduce the number of colours or layers.
- **H6020 and H6022:** Drawings are not interchangeable.  Studio previews frame order and timing, not motion effects.
  File import is unavailable.
- **H6020 and H6008:** Home Assistant cannot apply custom music effects on H6020 or start music on H6008.
- **H1A42:** Illumination and White Light are unavailable because the lamp refuses them.
- **H61E5:** Individual segments do not support Kelvin control.  Use RGB instead.
- **H6093:** Initialisation replaces the current appearance.  Direct star and aurora edits require protocol 1/1.
  On other controllers, create a complete Projection effect in Studio.
- **White balance:** Home Assistant cannot reset the gains to the lamp's defaults.

## Brightness and segment controls

- **H6117 and H6102:** Brightness may differ from the reference on H6117 with 1.x hardware and on freshly paired H6102 strips with firmware 1.02.00.
- **H6195:** Brightness and music controls can differ when the strip does not advertise its protocol ID.
- **H60A1:** Panel brightness is write-only and individual segment brightness is unavailable without a protocol ID.
  Only firmware 1.02.20 with hardware 1.04.03 offers colour controls without that ID.
- **H60A6:** Without a protocol ID, only firmware 1.00.41 with hardware 1.04.03 offers colour controls.
  Other versions without an ID cannot leave a scene using **Effect Off**.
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
- **H6046, H6053 and H6144:** **Effect Off** skips segment brightness values above 100%.
- **H6181:** A white report without a temperature cannot restore the exact colour.
- **H6076, H61E5 and H617A:** Some scenes lack speed controls because applying the default would change the effect.

## Device and connection limits

- **DreamView:** Home Assistant can manage existing groups but cannot create, clear or delete them.
  Hold mode can prevent DreamView from connecting to a member.  Release the member's Bluetooth connection first.
  H66A0 supports group brightness but not individual member brightness or connection changes.
- **H6195:** Only one Bluetooth connection is available.  Close the other connection if Home Assistant cannot connect.
- **H7025:** Setup can complete without a hardware version when the lamp does not report one.
- **H6159 and H6182:** Features that require a firmware version stay unavailable until the lamp reports it.
- **Large uploads:** An acknowledgement arriving more than six seconds after the last packet can cause the upload to fail.
- **Segment reads:** A lamp that returns the wrong page number can cause the read to time out.
- **Four-zone video:** Partial changes require all current settings.  Avoid changing the lamp from another controller while applying an update.
- **Picture and capture video:** If the current picture or softness is unknown or invalid, select all settings together.
