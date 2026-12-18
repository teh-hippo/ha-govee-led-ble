meta:
  id: bulb_drawing
  title: Chromatic bulb drawing
  endian: le
  imports:
    - shared_values
    - matrix_layers
seq:
  - id: marker
    contents: [0x5a]
  - id: background
    type: shared_values::rgb
  - id: brightness
    type: u1
  - id: show_type
    type: u1
    enum: shared_values::drawing_mode
  - id: num_layers
    type: u1
    valid:
      min: 1
      max: 3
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
      - id: len_data
        type: u2
        valid:
          expr: length == len_data + 13
      - id: data
        type: matrix_layers::colour_groups
        size: len_data
      - id: speed
        type: u1
      - id: brightness
        type: u1
      - id: action
        type: u1
        valid:
          max: 6
      - id: priority
        type: u1
      - id: duration
        type: u2
      - id: reserved
        contents: [0, 0, 0, 0]
