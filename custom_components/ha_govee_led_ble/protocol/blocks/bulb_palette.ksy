meta:
  id: bulb_palette
  title: Bulb string single-effect palette
  imports:
    - shared_values
enums:
  effect:
    10: dyeing
    12: retrace
    13: spray
    14: streamer
    15: glimmer
    16: star_flash
    17: pile_up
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
  - id: direction
    type: u1
    if: family == effect::streamer or family == effect::pile_up
  - id: variant
    type: u1
  - id: line_width
    type: u1
    if: family == effect::dyeing
    valid:
      min: 1
      max: 3
  - id: spray_width
    type: u1
    if: family == effect::spray
  - id: spray_gap
    type: u1
    if: family == effect::spray
  - id: background
    type: shared_values::rgb
    if: family == effect::star_flash
  - id: num_colours
    type: u1
    valid:
      min: 1
      max: 8
  - id: colours
    type: shared_values::rgb
    repeat: expr
    repeat-expr: num_colours
