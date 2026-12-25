meta:
  id: counted_palette_music
  title: Counted-palette music body
  endian: le
  imports:
    - shared_values
enums:
  rotation:
    0: clockwise
    1: counterclockwise
  panel_mode:
    0x84: splash
    0xa3: orbit
    0x92: ripple
    0x85: spring
    0x51: meteor
  outdoor_mode:
    0x31: shiny
    0x4a: jumping
    0x48: hopping
    0x51: firefly
    0x71: rolling
types:
  panel:
    seq:
      - id: mode
        type: u1
        enum: panel_mode
        valid:
          in-enum: true
      - id: num_palette
        type: u1
      - id: palette
        type: shared_values::rgb
        repeat: expr
        repeat-expr: num_palette
      - id: tail
        type:
          switch-on: mode
          cases:
            'panel_mode::splash': empty
            'panel_mode::orbit': empty
            'panel_mode::ripple': empty
            'panel_mode::spring': empty
            'panel_mode::meteor': empty
      - id: padding
        type: u1
        valid: 0
        repeat: eos
  outdoor:
    seq:
      - id: mode
        type: u1
        enum: outdoor_mode
        valid:
          in-enum: true
      - id: num_palette
        type: u1
      - id: palette
        type: shared_values::rgb
        repeat: expr
        repeat-expr: num_palette
      - id: tail
        type:
          switch-on: mode
          cases:
            'outdoor_mode::shiny': outdoor_shiny
            'outdoor_mode::jumping': direction
            'outdoor_mode::hopping': background_brightness
            'outdoor_mode::firefly': empty
            'outdoor_mode::rolling': direction
      - id: padding
        type: u1
        valid: 0
        repeat: eos
  empty:
    seq: []
  outdoor_shiny:
    seq:
      - id: minimum_brightness
        type: u1
      - id: maximum_brightness
        type: u1
      - id: speed
        type: u1
  direction:
    seq:
      - id: direction
        type: u1
        enum: rotation
        valid:
          in-enum: true
  background_brightness:
    seq:
      - id: background
        type: shared_values::rgb
      - id: relative_brightness
        type: u1
