meta:
  id: h6020_scene_body
  title: H6020 stock scene catalogue and upload bodies
  endian: le
  imports:
    - govee_shared
doc: |
  H6020 stock scenes have a 0x50 catalogue marker before the length-prefixed
  upload body. Ordinary Scenes routes family 764 over A3/58 and family 770
  over A4/58. The latter preserves three ordered groups of PNG layers.
  Structure is based on the exact-SKU app encoder and catalogue. Hardware
  acceptance and revision coverage are not established by this schema.
seq:
  - id: marker
    contents: [0x50]
  - id: wire
    size-eos: true
    type: effect_body
types:
  effect_body:
    seq:
      - id: len_effect
        type: u2
        valid: _io.size - 2
      - id: effect
        size: len_effect
        type: effect_payload
  effect_payload:
    seq:
      - id: kind
        type: u1
        valid:
          min: 1
          max: 0x16
      - id: body
        size-eos: true
        type:
          switch-on: kind
          cases:
            0x16: graffiti
  graffiti:
    seq:
      - id: background
        type: govee_shared::rgb
      - id: brightness
        type: u1
      - id: group_mode
        type: u1
      - id: top
        type: 'layer_group(group_mode == 0xff ? 5 : 0)'
      - id: middle
        type: layer_group(10)
      - id: bottom
        type: 'layer_group(group_mode == 0xff ? 5 : 0)'
      - id: remainder
        size-eos: true
        valid:
          expr: _.size == 0
  layer_group:
    params:
      - id: capacity
        type: u1
    seq:
      - id: num_layers
        type: u1
        valid:
          max: capacity
      - id: layers
        type: layer
        repeat: expr
        repeat-expr: num_layers
  layer:
    seq:
      - id: len_record
        type: u2
      - id: record
        size: len_record
        type: layer_record
  layer_record:
    seq:
      - id: kind
        type: u1
      - id: len_image
        type: u2
        valid: _io.size - 11
      - id: image
        size: len_image
      - id: animation_prefix
        size: 3
      - id: ordinal
        type: u1
      - id: animation_suffix
        size: 4
  a3_envelope:
    seq:
      - id: marker
        contents: [0x01]
      - id: frame_count
        type: u1
      - id: subtype
        contents: [0x58]
      - id: len_effect
        type: u2
      - id: effect
        size: len_effect
        type: effect_payload
        valid:
          expr: _.kind != 0x16
      - id: padding
        type: u1
        repeat: eos
        valid: 0
