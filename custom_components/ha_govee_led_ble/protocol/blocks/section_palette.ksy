meta:
  id: section_palette
  title: Single or paired section palettes
  imports:
    - shared_values
enums:
  layout:
    0x99: paired
seq:
  - id: marker
    contents: [0x0b]
  - id: family
    type: u1
  - id: single
    type: settings(family)
    if: family != layout::paired.to_i
  - id: sections
    type: section
    if: family == layout::paired.to_i
    repeat: expr
    repeat-expr: section_count
  - id: padding
    type: u1
    valid: 0
    repeat: eos
instances:
  section_count:
    value: 2
  encoded_size:
    value: '2 + (family == layout::paired.to_i ? sections[0].encoded_size + sections[1].encoded_size : single.encoded_size) + padding.size'
types:
  section:
    instances:
      encoded_size:
        value: 2 + len_body
    seq:
      - id: family
        type: u1
      - id: len_body
        type: u1
        valid:
          expr: '(family == 0 and _ == 0) or (family != 0 and _ >= 6)'
      - id: body
        type: settings(family)
        size: len_body
        if: family != 0
  settings:
    instances:
      has_secondary:
        value: family == 110 or family == 113
      encoded_size:
        value: '2 + primary.encoded_size + (has_secondary ? secondary.encoded_size : 0)'
    params:
      - id: family
        type: u1
    seq:
      - id: variant
        type: u1
      - id: speed
        type: u1
        valid:
          expr: '_ >= 1 and _ <= 100 and (family != 113 or _ == 50)'
      - id: secondary
        type: palette
        if: has_secondary
      - id: primary
        type: palette
  palette:
    instances:
      encoded_size:
        value: 1 + num_colours * sizeof<shared_values::rgb>
    seq:
      - id: num_colours
        type: u1
        valid:
          min: 1
          max: 8
      - id: colours
        type: shared_values::rgb
        repeat: expr
        repeat-expr: num_colours
