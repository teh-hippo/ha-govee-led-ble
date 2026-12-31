# Known problems

- **Presets started elsewhere:** The light may report which preset is playing without its speed, sensitivity or colour.
- **DreamView:** Home Assistant can control existing groups but cannot create, clear or delete them.
  While Home Assistant is connected to a member, DreamView may be unable to connect to it.  Disable the member's entry in Home Assistant first.
- **Other controllers:** While a phone or another controller is connected to a light, Home Assistant may be unable to connect.  Close the other connection first.
- **Large uploads:** An upload fails if the light does not acknowledge it in time.  Try again; the next request reconnects.
- **Video:** If changing one video setting is refused, select all of them together.
- **White balance:** Home Assistant cannot reset it to the light's defaults.
