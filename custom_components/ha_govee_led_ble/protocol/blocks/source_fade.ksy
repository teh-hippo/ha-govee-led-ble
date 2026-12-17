meta:
  id: source_fade
  title: Whole or single-source fade
  endian: le
  imports:
    - shared_values
seq:
  - id: layout
    type: u1
  - id: body
    type:
      switch-on: layout
      cases:
        1: whole
        13: advanced
        _: sections
  - id: padding
    type: u1
    valid: 0
    repeat: eos
types:
  whole:
    seq:
      - id: variant
        contents: [0]
      - id: fade
        type: palette
  advanced:
    seq:
      - id: top_disabled
        contents: [0, 0]
      - id: side_family
        contents: [1]
      - id: len_side
        type: u1
      - id: side
        size: len_side
        type: whole
        valid:
          expr: len_side == 3 + _.fade.num_colours * 3
  sections:
    seq:
      - id: length_high
        contents: [0]
      - id: len_top
        type: u1
      - id: top
        type: ripple
        size: len_top
        valid:
          expr: 'len_top == (_.enabled == 1 ? 6 + _.fade.num_colours * 3 : 3)'
      - id: len_side
        type: u1
        valid:
          expr: _root.layout == len_top + _ + 4
      - id: side
        type: side_zone
        size: len_side
        valid:
          expr: '_.family == 2 - top.enabled and len_side == (top.enabled == 1 ? 1 : 3 + _.fade.num_colours * 3)'
      - id: bottom_disabled
        contents: [1, 1]
  ripple:
    seq:
      - id: flow_speed
        type: u1
        valid:
          max: 100
      - id: direction
        contents: [1]
      - id: enabled
        type: u1
        valid:
          any-of: [0, 1]
      - id: family
        contents: [2]
        if: enabled == 1
      - id: fade
        type: palette
        if: enabled == 1
  side_zone:
    seq:
      - id: family
        type: u1
        valid:
          any-of: [1, 2]
      - id: fade
        type: palette
        if: family == 2
  palette:
    seq:
      - id: speed
        type: u1
        valid:
          min: 1
          max: 100
      - id: num_colours
        type: u1
        valid:
          min: 2
          max: 8
      - id: colours
        type: shared_values::rgb
        repeat: expr
        repeat-expr: num_colours
