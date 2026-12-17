meta:
  id: sized_palette_diy
  title: Length-prefixed single-effect palette DIY body
  endian: le
  imports:
    - shared_values
enums:
  effect:
    0: gradient
    1: breathe
    2: jumping
    3: twinkle
    4: marquee
    5: gleam
    6: bloom
    7: rainbow
    8: graffiti
    9: dripping
  movement:
    0x0d: up
    0x0e: down
seq:
  - id: len_body
    type: u2
    doc: Counts only the bytes after the length field.
  - id: variant
    type: u1
    enum: effect
    valid:
      in-enum: true
  - id: direction
    type: u1
    enum: movement
    if: has_direction
    valid:
      in-enum: true
  - id: speed
    type: u1
  - id: num_colours
    type: u1
    valid:
      expr: _ >= 1 and len_body == body_size
  - id: colours
    type: shared_values::rgb
    repeat: expr
    repeat-expr: num_colours
instances:
  body_size:
    value: '3 + (has_direction ? 1 : 0) + num_colours * sizeof<shared_values::rgb>'
  encoded_size:
    value: sizeof<u2> + len_body
  has_direction:
    value: variant == effect::marquee or variant == effect::bloom or variant == effect::rainbow
