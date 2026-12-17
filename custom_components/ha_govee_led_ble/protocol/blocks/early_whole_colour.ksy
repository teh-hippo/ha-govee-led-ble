meta:
  id: early_whole_colour
  title: Early whole-device RGB and temperature companion command
  imports:
    - shared_values
doc: |
  The temperature byte is a flag, not a Kelvin value. When set, the companion
  RGB carries the temperature colour; direct RGB remains a separate field.
seq:
  - id: header
    contents: [0x33, 0x05, 0x02]
  - id: body
    type: colour
  - id: checksum
    type: u1
types:
  colour:
    seq:
      - id: rgb_direct
        type: shared_values::rgb
      - id: is_temperature
        type: u1
        valid:
          max: 1
      - id: rgb_preview
        type: shared_values::rgb
      - id: unknown_tail
        size: 9
