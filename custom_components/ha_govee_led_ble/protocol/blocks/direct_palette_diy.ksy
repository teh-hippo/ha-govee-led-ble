meta:
  id: direct_palette_diy
  title: Direct single-effect palette DIY body
  imports:
    - shared_values
seq:
  - id: variant
    type: u1
    enum: effect
    valid:
      in-enum: true
  - id: speed
    type: u1
  - id: parameters
    type:
      switch-on: variant
      cases:
        'effect::retrace': retrace
        'effect::spray': spray
        'effect::streamer': streamer
        'effect::glimmer': glimmer
        'effect::star_flash': star_flash
        'effect::pile_up': pile_up
  - id: num_colours
    type: u1
    valid:
      min: 1
  - id: colours
    type: shared_values::rgb
    repeat: expr
    repeat-expr: num_colours
instances:
  size_without_parameters:
    value: 3 + num_colours * sizeof<shared_values::rgb>
enums:
  effect:
    0x0c: retrace
    0x0d: spray
    0x0e: streamer
    0x0f: glimmer
    0x10: star_flash
    0x11: pile_up
types:
  retrace:
    instances:
      encoded_size:
        value: sizeof<retrace>
    seq:
      - id: quantity
        type: u1
  spray:
    instances:
      encoded_size:
        value: sizeof<spray>
    seq:
      - id: style
        type: u1
      - id: injections
        type: u1
      - id: interval
        type: u1
  streamer:
    instances:
      encoded_size:
        value: sizeof<streamer>
    seq:
      - id: direction
        type: u1
      - id: reverse
        type: u1
        valid:
          max: 1
  glimmer:
    instances:
      encoded_size:
        value: sizeof<glimmer>
    seq:
      - id: density
        type: u1
  star_flash:
    instances:
      encoded_size:
        value: sizeof<star_flash>
    seq:
      - id: density
        type: u1
      - id: background
        type: shared_values::rgb
  pile_up:
    instances:
      encoded_size:
        value: sizeof<pile_up>
    seq:
      - id: direction
        type: u1
      - id: return_flag
        type: u1
        valid:
          max: 1
