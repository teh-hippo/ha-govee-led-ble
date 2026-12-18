meta:
  id: chromatic_palette
  title: Chromatic bulb palette and group child
  imports:
    - shared_values
enums:
  effect:
    1: fade
    2: rainbow
    3: star_flash
    4: fire
    5: stretch
    6: cover
    7: separation
    8: flowing
    9: twinkle
    10: dyeing
    11: firefly
    12: glow
    13: mist
    14: colour_wall
seq:
  - id: family
    type: u1
    enum: effect
    valid:
      in-enum: true
  - id: speed
    type: u1
    valid:
      max: 100
  - id: style
    type: u1
    if: has_style
  - id: direction
    type: u1
    if: has_direction
  - id: enabled
    type: u1
    if: has_switch
    valid:
      max: 1
  - id: line_width
    type: u1
    if: family == effect::dyeing
    valid:
      min: 1
      max: 3
  - id: background
    type: shared_values::rgb
    if: has_background
  - id: density
    type: u1
    if: family == effect::star_flash
    valid:
      min: 1
      max: 3
  - id: num_colours
    type: u1
    valid:
      min: 1
      max: 8
  - id: colours
    type: shared_values::rgb
    repeat: expr
    repeat-expr: num_colours
instances:
  has_style:
    value: not has_switch and family != effect::dyeing
  has_direction:
    value: >-
      family == effect::rainbow or family == effect::fire or family == effect::colour_wall
      or family == effect::separation or family == effect::flowing or family == effect::twinkle or family == effect::dyeing
  has_switch:
    value: family == effect::separation or family == effect::flowing or family == effect::twinkle or family == effect::mist
  has_background:
    value: family == effect::star_flash or family == effect::twinkle or family == effect::mist
