meta:
  id: scene_groups
  title: Group scene layout, assignment and activation
  endian: le
  bit-endian: le
  imports:
    - effect_bodies
enums:
  limit:
    5: max_groups
  editor_action:
    0: open
    1: close
types:
  geometry:
    seq:
      - id: changed
        type: u1
      - id: num_groups
        type: u1
        valid:
          min: 1
          max: limit::max_groups.to_i
      - id: lengths
        type: u2
        valid:
          min: 1
        repeat: expr
        repeat-expr: num_groups
      - id: reversed
        type: b1
        repeat: expr
        repeat-expr: 8
      - id: unknown_tail
        size-eos: true
  editor:
    doc: Opens or closes the lamp's group layout editor around a layout write.
    seq:
      - id: action
        type: u1
        enum: editor_action
        valid:
          in-enum: true
      - id: padding
        type: u1
        valid: 0
        repeat: eos
  layout:
    doc: |
      Saves group lengths and directions. A zero first byte with a group index in
      place of 0xff only previews a boundary; this type admits the saved form only.
    instances:
      padding_size:
        value: 13 - sizeof<u2> * num_lengths
    seq:
      - id: save
        contents: [0x01]
      - id: num_lengths
        type: u1
        valid:
          min: 1
          max: limit::max_groups.to_i
      - id: highlighted
        contents: [0xff]
      - id: lengths
        type: u2
        valid:
          min: 1
        repeat: expr
        repeat-expr: num_lengths
      - id: reversed
        type: b1
        repeat: expr
        repeat-expr: 8
      - id: padding
        type: u1
        valid: 0
        repeat: eos
  assignment:
    seq:
      - id: operation
        contents: [0x06, 0x04, 0x00]
      - id: group_mask
        type: u2
        valid:
          min: 1
          max: (1 << limit::max_groups.to_i) - 1
      - id: code
        type: u2
        valid:
          min: 1
      - id: len_scene
        type: u2
      - id: opcode
        type: u1
        enum: effect_bodies::upload_subtype
        valid:
          any-of: [effect_bodies::upload_subtype::palette_scene, effect_bodies::upload_subtype::layered_effect]
        if: len_scene > 0
      - id: scene
        size: len_scene
        type:
          switch-on: opcode
          cases:
            'effect_bodies::upload_subtype::palette_scene': effect_bodies::palette_scene
            'effect_bodies::upload_subtype::layered_effect': effect_bodies::layered_effect
        if: len_scene > 0
      - id: padding
        type: u1
        valid: 0
        repeat: eos
    instances:
      encoded_size:
        value: 'operation.size + sizeof<u2> * 3 + (len_scene > 0 ? sizeof<u1> + len_scene : 0)'
  selector:
    instances:
      padding_size:
        value: 16 - sizeof<u2> - limit::max_groups.to_i
    seq:
      - id: composite_id
        type: u2
        valid: 0
      - id: enabled
        type: u1
        valid:
          max: 1
        repeat: expr
        repeat-expr: limit::max_groups.to_i
      - id: padding
        type: u1
        valid: 0
        repeat: eos
  mode:
    seq:
      - id: composite_id
        type: s2
      - id: codes
        type: s2
        repeat: expr
        repeat-expr: limit::max_groups.to_i
      - id: unknown_tail
        size-eos: true
