meta:
  id: source_parts
  title: Separate top, side and white source controls
  bit-endian: be
  imports:
    - shared_values
enums:
  light:
    1: top
    2: side
    3: white
  setting:
    1: colour
    2: brightness
    3: ripple
  positions:
    0xff: side
    0x100: top
seq:
  - id: header
    contents: [0x33, 0x05, 0x2c]
  - id: body
    type: command
    size: 16
  - id: checksum
    type: u1
types:
  command:
    seq:
      - id: source
        type: u1
        enum: light
        valid:
          in-enum: true
      - id: operation
        type: u1
        enum: setting
        valid:
          expr: _ == setting::colour or _ == setting::brightness or (_ == setting::ripple and source == light::top)
      - id: rgb
        type: shared_values::rgb
        if: source != light::white and operation == setting::colour
      - id: kelvin
        type: u2be
        if: operation == setting::colour
      - id: level
        type: u1
        if: operation != setting::colour
        valid:
          expr: 'operation == setting::ripple ? _ <= 100 : source != light::white or (_ >= 1 and _ <= 100)'
      - id: mask
        type: u2le
        if: source == light::side
        valid:
          min: 1
          max: positions::side.to_i
      - id: padding
        size: len_padding
    instances:
      len_padding:
        value: '14 - (operation == setting::colour ? (source == light::white ? 2 : 5) : 1) - (source == light::side ? 2 : 0)'
  flags:
    seq:
      - id: is_on
        type: b1
      - id: part_1
        type: b1
      - id: part_2
        type: b1
      - id: part_3
        type: b1
      - id: unknown
        type: b4
  report:
    seq:
      - id: prefix
        type: u1
      - id: switches
        type: flags
  detail:
    seq:
      - id: switches
        type: flags
      - id: appearance
        type: appearance
  appearance:
    seq:
      - id: top_kelvin
        type: u2be
      - id: ripple_speed
        type: u1
      - id: bottom_kelvin
        type: u2be
      - id: bottom_level
        type: u1
