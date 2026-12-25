meta:
  id: counted_palette_music
  title: Counted-palette music body
  endian: le
  imports:
    - shared_values
enums:
  curtain_mode:
    84: spectrum
    86: floating_mist
    87: cross_star
    101: meteor_shower
    102: dream_colour
    103: falling_sand
    126: christmas_night
    127: colour_flip
  mist_position:
    0: top_left
    1: middle_left
    2: bottom_left
    3: top_centre
    4: centre
    5: bottom_centre
    6: top_right
    7: middle_right
    8: bottom_right
    9: random
  mist_column:
    0: left
    10: centre
    19: right
    255: random
  mist_row:
    0: bottom
    13: middle
    25: top
    255: random
  vertical_direction:
    0: up
    1: down
  outline:
    0: circle
    1: rectangle
    2: diamond
    255: mixed
  backlight_style:
    0: soft
    1: dynamic
  music_style:
    0: dynamic
    1: soft
  rotation:
    0: clockwise
    1: counterclockwise
  beat_direction:
    0: clockwise
    1: counterclockwise
    2: centre
  flow_direction:
    0: left
    1: right
  colour_change:
    0: single
    1: multi
  backlight_mode:
    0x04: rhythm
    0xae: expansion
    0x34: piano
    0x48: pulse
    0x51: flowing
    0x49: rolling
  panel_mode:
    0x84: splash
    0xa3: orbit
    0x92: ripple
    0x85: spring
    0x51: meteor
  strip_mode:
    0x84: splash
    0xa3: orbit
    0x92: ripple
    0x85: spring
    0x8b: meteor
  bar_mode:
    101: energetic
    75: rhythm
    102: jumping_ball
    81: luminous
    103: beat
    80: torch
    104: rainbow_ring
    49: glitter
  heads_mode:
    0x83: stippling
    0x4b: rhythm
    0x48: hopping
    0x63: colourful
    0x51: luminous
    0x49: rolling
    0x43: bloom
  outdoor_mode:
    0x31: shiny
    0x4a: jumping
    0x48: hopping
    0x51: firefly
    0x71: rolling
  camera_mode:
    0x84: splash
    0x85: spring
    0x55: painting
    0xa9: beat
    0x78: windmill
    0x53: flowing_light
types:
  curtain:
    seq:
      - id: mode
        type: u1
        enum: curtain_mode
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
            'curtain_mode::meteor_shower': camera_direction
            'curtain_mode::cross_star': empty
            'curtain_mode::dream_colour': outline_choice
            'curtain_mode::floating_mist': mist_origin
            'curtain_mode::spectrum': vertical_spectrum
            'curtain_mode::falling_sand': empty
            'curtain_mode::colour_flip': empty
            'curtain_mode::christmas_night': base_light
      - id: padding
        type: u1
        valid: 0
        repeat: eos
  outline_choice:
    seq:
      - id: shape
        type: u1
        enum: outline
        valid:
          in-enum: true
      - id: reserved
        contents: [0, 0, 0, 0]
  mist_origin:
    seq:
      - id: column
        type: u1
        enum: mist_column
        valid:
          in-enum: true
      - id: row
        type: u1
        enum: mist_row
        valid:
          in-enum: true
  vertical_spectrum:
    seq:
      - id: ball_colour
        type: shared_values::rgb
      - id: direction
        type: u1
        enum: vertical_direction
        valid:
          in-enum: true
      - id: colourful_effect
        type: u1
        valid:
          max: 1
  base_light:
    seq:
      - id: base_colour
        type: shared_values::rgb
  backlight:
    seq:
      - id: mode
        type: u1
        enum: backlight_mode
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
            'backlight_mode::rhythm': backlight_rhythm
            'backlight_mode::expansion': empty
            'backlight_mode::piano': empty
            'backlight_mode::pulse': empty
            'backlight_mode::flowing': empty
            'backlight_mode::rolling': empty
      - id: padding
        type: u1
        valid: 0
        repeat: eos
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
  strip:
    seq:
      - id: mode
        type: u1
        enum: strip_mode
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
            'strip_mode::splash': empty
            'strip_mode::orbit': empty
            'strip_mode::ripple': empty
            'strip_mode::spring': empty
            'strip_mode::meteor': empty
      - id: padding
        type: u1
        valid: 0
        repeat: eos
  bar:
    seq:
      - id: mode
        type: u1
        enum: bar_mode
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
            'bar_mode::energetic': bass
            'bar_mode::rhythm': rhythm_bass
            'bar_mode::jumping_ball': bass
            'bar_mode::luminous': bass
            'bar_mode::beat': bass
            'bar_mode::torch': bass
            'bar_mode::rainbow_ring': bass
            'bar_mode::glitter': bass
      - id: padding
        type: u1
        valid: 0
        repeat: eos
  bass:
    seq:
      - id: heavy_bass
        type: u1
        valid:
          max: 1
  rhythm_bass:
    seq:
      - id: style
        type: u1
        enum: music_style
      - id: heavy_bass
        type: u1
        valid:
          max: 1
  heads:
    seq:
      - id: mode
        type: u1
        enum: heads_mode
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
            'heads_mode::stippling': empty
            'heads_mode::rhythm': style
            'heads_mode::hopping': base_brightness
            'heads_mode::colourful': empty
            'heads_mode::luminous': empty
            'heads_mode::rolling': empty
            'heads_mode::bloom': style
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
  camera:
    seq:
      - id: mode
        type: u1
        enum: camera_mode
        valid:
          in-enum: true
      - id: num_palette
        type: u1
        valid:
          min: 'mode == camera_mode::windmill ? 2 : 1'
          max: 8
      - id: palette
        type: shared_values::rgb
        repeat: expr
        repeat-expr: num_palette
      - id: tail
        type:
          switch-on: mode
          cases:
            'camera_mode::splash': empty
            'camera_mode::spring': empty
            'camera_mode::painting': camera_painting
            'camera_mode::beat': camera_beat
            'camera_mode::windmill': empty
            'camera_mode::flowing_light': camera_direction
      - id: padding
        type: u1
        valid: 0
        repeat: eos
  backlight_rhythm:
    seq:
      - id: style
        type: u1
        enum: backlight_style
        valid:
          in-enum: true
  style:
    seq:
      - id: style
        type: u1
        enum: music_style
        valid:
          in-enum: true
  empty:
    seq: []
  base_brightness:
    seq:
      - id: base_colour
        type: shared_values::rgb
      - id: relative_brightness
        type: u1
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
  camera_direction:
    seq:
      - id: direction
        type: u1
        enum: flow_direction
        valid:
          in-enum: true
  camera_painting:
    seq:
      - id: colour_change
        type: u1
        enum: colour_change
        valid:
          in-enum: true
  camera_beat:
    seq:
      - id: prefix
        contents: [1]
      - id: direction
        type: u1
        enum: beat_direction
        valid:
          in-enum: true
