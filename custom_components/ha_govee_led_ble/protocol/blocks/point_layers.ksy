meta:
  id: point_layers
  title: Native point-group paint layers
  endian: le
  imports:
    - shared_values
doc: |
  Length-bounded layers retain unknown parameters and extension bytes. The
  marker is part of the effect body, separate from the upload envelope.
seq:
  - id: marker
    type: u1
    enum: format
    valid:
      in-enum: true
  - id: imported_marker
    type: u1
    enum: format
    valid: format::direct
    if: marker == format::imported
  - id: background
    type: shared_values::rgb
  - id: background_brightness
    type: u1
  - id: show_type
    type: u1
  - id: num_layers
    type: u1
  - id: layers
    type: layer
    repeat: expr
    repeat-expr: num_layers
  - id: unknown_tail
    size-eos: true
types:
  layer:
    seq:
      - id: length
        type: u2
        doc: Number of bytes following this field, including the kind byte.
      - id: kind
        type: u1
        enum: layer_kind
      - id: body
        size: length - 1
        type:
          switch-on: kind
          cases:
            'layer_kind::point_groups': point_groups
            _: unknown_body
  point_groups:
    seq:
      - id: len_data
        type: u2
        doc: Byte length of the group count and colour groups.
      - id: data
        type: colour_groups
        size: len_data
      - id: action
        type: u1
        enum: action_code
      - id: speed
        type: u1
      - id: brightness
        type: u1
      - id: priority
        type: u1
      - id: duration
        type: u2
      - id: unknown_tail
        size: 4
      - id: trailing
        size-eos: true
  colour_groups:
    seq:
      - id: num_groups
        type: u2
      - id: groups
        type: colour_group
        repeat: expr
        repeat-expr: num_groups
      - id: unknown_tail
        size-eos: true
  colour_group:
    seq:
      - id: num_indices
        type: u2
      - id: colour
        type: shared_values::rgb
      - id: indices
        type: u1
        repeat: expr
        repeat-expr: num_indices
  unknown_body:
    seq:
      - id: data
        size-eos: true
enums:
  format:
    0x20: direct
    0x50: imported
  layer_kind:
    3: point_groups
  action_code:
    1: action_1
    2: action_2
    3: action_3
    4: action_4
    5: action_5
    6: action_6
    7: action_7
