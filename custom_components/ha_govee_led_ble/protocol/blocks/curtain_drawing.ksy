meta:
  id: curtain_drawing
  title: Single curtain painting layers
  endian: le
  imports:
    - shared_values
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
      - id: len_record
        type: u2
      - id: record
        type: painting
        size: len_record
  painting:
    seq:
      - id: kind
        contents: [0]
      - id: len_image
        type: u2
      - id: image
        size: len_image
      - id: action
        type: u1
      - id: speed
        type: u1
      - id: brightness
        type: u1
      - id: priority
        type: u1
      - id: duration
        type: u2
