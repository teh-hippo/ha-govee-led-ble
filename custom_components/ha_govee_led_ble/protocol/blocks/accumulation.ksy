meta:
  id: accumulation
  title: Direct accumulation effect body
  imports:
    - shared_values
seq:
  - id: effect
    contents: [0x22]
  - id: speed
    type: u1
  - id: direction
    type: u1
  - id: return_flag
    type: u1
  - id: num_colours
    type: u1
  - id: colours
    type: shared_values::rgb
    repeat: expr
    repeat-expr: num_colours
