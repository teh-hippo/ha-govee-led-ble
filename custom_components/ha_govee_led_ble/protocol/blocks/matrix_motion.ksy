meta:
  id: matrix_motion
  title: Length-prefixed matrix motion with a counted RGB palette
  endian: le
  imports:
    - shared_values
seq:
  - id: len_body
    type: u2
  - id: motion
    type: u1
    enum: effect
    valid:
      in-enum: true
  - id: speed
    type: u1
  - id: direction
    type: u1
    enum: movement
    if: has_direction
  - id: shape
    type: u1
    enum: outline
    if: has_shape
  - id: reserved
    contents: [0, 0]
    if: has_reserved
  - id: width
    type: u1
    if: has_width
  - id: cube
    type: u1
    if: has_cube
  - id: count
    type: u1
    if: has_count
  - id: ball_setting
    contents: [3]
    if: has_ball
  - id: trail
    type: u1
    if: has_ball
  - id: ripple_settings
    contents: [1, 1]
    if: has_ripple
  - id: mode
    contents: [0]
    if: has_mode
  - id: kaleidoscope_mode
    contents: [1]
    if: has_kaleidoscope_mode
  - id: background
    type: shared_values::rgb
    if: has_background
  - id: num_colours
    type: u1
  - id: colours
    type: shared_values::rgb
    repeat: expr
    repeat-expr: num_colours
instances:
  encoded_size:
    value: sizeof<u2> + len_body
  body_size:
    value: >-
      3 + has_direction.to_i + has_shape.to_i + has_width.to_i + has_cube.to_i + has_count.to_i
      + (has_reserved ? reserved.size : 0) + (has_ball ? ball_setting.size + 1 : 0)
      + (has_ripple ? ripple_settings.size : 0) + (has_mode ? mode.size : 0)
      + (has_kaleidoscope_mode ? kaleidoscope_mode.size : 0)
      + (num_colours + has_background.to_i) * sizeof<shared_values::rgb>
  has_reserved:
    value: motion == effect::flexing_shape
  has_cube:
    value: motion == effect::candy_crush
  has_count:
    value: has_ball or motion == effect::snake
  has_ball:
    value: motion == effect::bouncing_ball
  has_ripple:
    value: motion == effect::ripple
  has_mode:
    value: motion == effect::flexing or motion == effect::flexing_shape or motion == effect::stacking or motion == effect::stacking_shape
  has_kaleidoscope_mode:
    value: motion == effect::kaleidoscope
  has_shape:
    value: motion == effect::flexing_shape or motion == effect::kaleidoscope or motion == effect::stacking_shape
  has_direction:
    value: has_shape or motion == effect::dream or motion == effect::smudge or motion == effect::flexing or motion == effect::stacking or motion == effect::alternate or motion == effect::alternate_shape or motion == effect::stripes
  has_width:
    value: motion == effect::kaleidoscope or motion == effect::stacking or motion == effect::stacking_shape or motion == effect::stripes
  has_background:
    value: motion == effect::hopping or motion == effect::fireworks or motion == effect::ripple or motion == effect::bouncing_ball or motion == effect::snake
enums:
  movement:
    1: up
    2: down
    4: diffuse
    5: gather
    6: vertical
    7: horizontal
    8: clockwise
    9: anticlockwise
  outline:
    1: circle
    2: square
    3: diamond
  effect:
    1: breathe
    2: gradient
    3: fire
    4: rainbow
    5: dream
    7: hopping
    8: fireworks
    9: smudge
    10: ripple
    11: flexing
    12: flexing_shape
    13: kaleidoscope
    14: stacking
    15: stacking_shape
    16: alternate
    17: alternate_shape
    18: bouncing_ball
    19: snake
    20: candy_crush
    21: stripes
