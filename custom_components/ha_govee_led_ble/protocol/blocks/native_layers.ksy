meta:
  id: native_layers
  title: Length-delimited native effect layers
  endian: le
  imports:
    - shared_values
doc: |
  Length-bounded layers retain unknown parameters and extension bytes. The
  marker is part of the effect body, separate from the upload envelope.
seq:
  - id: marker
    contents: [0x50]
  - id: len_payload
    type: u2
    doc: Byte length of the complete body following this field.
  - id: payload
    type: payload
    size: len_payload
types:
  payload:
    seq:
      - id: num_layers
        type: u1
      - id: num_backgrounds
        type: u1
      - id: backgrounds
        type: shared_values::rgb
        repeat: expr
        repeat-expr: num_backgrounds
      - id: background_brightness
        type: u1
      - id: layers
        type: layer
        repeat: expr
        repeat-expr: num_layers
      - id: unknown_tail
        size-eos: true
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
            'layer_kind::area_flow': area_flow
            'layer_kind::line_flow': line_flow
            'layer_kind::spread_gather': spread_gather
            'layer_kind::rotation': rotation
            'layer_kind::random_breathing': random_breathing
            'layer_kind::meteor': meteor
            'layer_kind::random_gradient': random_gradient
            'layer_kind::fade': single_parameter
            'layer_kind::breathing': single_parameter
            'layer_kind::flashing': single_parameter
            _: unknown_body
  palette:
    seq:
      - id: num_colours
        type: u1
      - id: colours
        type: shared_values::rgb
        repeat: expr
        repeat-expr: num_colours
  area_flow:
    seq:
      - id: speed
        type: u1
      - id: start_x
        type: s1
      - id: start_y
        type: s1
      - id: width
        type: u1
      - id: height
        type: u1
      - id: direction
        type: u1
      - id: point_1_x
        type: s1
      - id: point_1_y
        type: s1
      - id: point_2_x
        type: s1
      - id: point_2_y
        type: s1
      - id: scale_start
        type: u1
      - id: scale_end
        type: u1
      - id: mode
        type: u1
      - id: rebound
        type: u1
      - id: palette
        type: palette
      - id: unknown_tail
        size-eos: true
  line_flow:
    seq:
      - id: speed
        type: u1
      - id: direction
        type: u1
      - id: random_points
        type: u1
      - id: num_points
        type: u1
        valid:
          min: 1
      - id: points
        type: u1
        repeat: expr
        repeat-expr: num_points
      - id: range_start
        type: u1
      - id: range_end
        type: u1
      - id: mode
        type: u1
      - id: colourful
        type: u1
      - id: rebound
        type: u1
      - id: palette
        type: palette
      - id: unknown_tail
        size-eos: true
  spread_gather:
    seq:
      - id: speed
        type: u1
      - id: mode
        type: u1
      - id: laps
        type: u1
      - id: direction
        type: u1
      - id: range_start
        type: u1
      - id: range_end
        type: u1
      - id: style
        type: u1
      - id: rebound
        type: u1
      - id: palette
        type: palette
      - id: unknown_tail
        size-eos: true
  rotation:
    seq:
      - id: speed
        type: u1
      - id: direction
        type: u1
      - id: angle
        type: u2
      - id: rebound
        type: u1
      - id: palette
        type: palette
      - id: unknown_tail
        size-eos: true
  random_breathing:
    seq:
      - id: speed
        type: u1
      - id: led_count
        type: u1
      - id: synchronised
        type: u1
      - id: palette
        type: palette
      - id: unknown_tail
        size-eos: true
  meteor:
    seq:
      - id: speed
        type: u1
      - id: direction
        type: u1
      - id: led_count
        type: u1
      - id: trail_length
        type: u1
      - id: interval_seconds
        type: u1
      - id: mode
        type: u1
      - id: palette
        type: palette
      - id: unknown_tail
        size-eos: true
  random_gradient:
    seq:
      - id: speed
        type: u1
      - id: block_min
        type: u1
      - id: block_max
        type: u1
      - id: palette
        type: palette
      - id: unknown_tail
        size-eos: true
  single_parameter:
    seq:
      - id: speed
        type: u1
      - id: mode
        type: u1
      - id: palette
        type: palette
      - id: unknown_tail
        size-eos: true
  unknown_body:
    seq:
      - id: data
        size-eos: true
enums:
  layer_kind:
    1: area_flow
    2: line_flow
    3: spread_gather
    4: rotation
    5: random_breathing
    6: meteor
    7: random_gradient
    8: fade
    9: breathing
    10: flashing
