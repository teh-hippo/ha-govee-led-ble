meta:
  id: matrix_layers
  title: Matrix coordinate layers
  endian: le
  imports:
    - shared_values
enums:
  marker:
    0x40: catalogue_motion
    0x41: catalogue_layers
    0x5a: upload
seq:
  - id: background
    type: shared_values::rgb
  - id: background_brightness
    type: u1
  - id: show_type
    type: u1
    enum: shared_values::drawing_mode
  - id: num_layers
    type: u1
  - id: layers
    type: layer
    repeat: expr
    repeat-expr: num_layers
types:
  layer:
    seq:
      - id: length
        type: u2
      - id: kind
        contents: [3]
      - id: body
        type: coordinate_layer
        size: length - 1
  coordinate_layer:
    seq:
      - id: len_data
        type: u2
      - id: data
        type: colour_groups
        size: len_data
      - id: speed
        type: u1
      - id: brightness
        type: u1
      - id: action
        type: u1
      - id: show_type
        type: u1
      - id: priority
        type: u1
      - id: duration
        type: u2
      - id: reserved
        contents: [0, 0, 0, 0]
  colour_groups:
    seq:
      - id: num_groups
        type: u1
      - id: groups
        type: colour_group
        repeat: expr
        repeat-expr: num_groups
  colour_group:
    seq:
      - id: num_indices
        type: u1
      - id: colour
        type: shared_values::rgb
      - id: indices
        type: u1
        repeat: expr
        repeat-expr: num_indices
