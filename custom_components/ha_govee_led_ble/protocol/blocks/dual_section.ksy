meta:
  id: dual_section
  title: Two independently bounded native colour sections
  endian: le
  imports:
    - shared_values
seq:
  - id: len_body
    type: u2
  - id: body
    size: len_body
    type: sections
instances:
  encoded_size:
    value: sizeof<u2> + len_body
types:
  sections:
    instances:
      encoded_size:
        value: 2 * sizeof<u2> + len_first + len_second + tail.size
    seq:
      - id: len_first
        type: u2
      - id: first
        size: len_first
        type: section(true)
      - id: len_second
        type: u2
      - id: second
        size: len_second
        type: section(false)
      - id: tail
        size-eos: true
  section:
    params:
      - id: first
        type: bool
    seq:
      - id: enabled
        type: u1
        valid:
          any-of: [0, 1]
      - id: effect
        type: u1
        if: enabled == 1
        valid:
          expr: 'first ? (_ >= 1 and _ <= 4) : ((_ >= 1 and _ <= 8) or _ == 10 or _ == 11 or (_ >= 13 and _ <= 15))'
      - id: speed
        type: u1
        if: enabled == 1
        valid:
          max: 100
      - id: parameter
        type: u1
        if: has_parameter
      - id: flag
        type: u1
        if: paired
      - id: kelvin
        type: u2
        if: temperature
      - id: background
        type: shared_values::rgb
        if: has_background
      - id: num_colours
        type: u1
        if: enabled == 1 and not temperature
        valid:
          min: 1
          max: 8
      - id: colours
        type: shared_values::rgb
        repeat: expr
        repeat-expr: num_colours
        if: enabled == 1 and not temperature
      - id: tail
        size-eos: true
    instances:
      encoded_size:
        value: >-
          1 + tail.size + (enabled == 0 ? 0 :
          2 + has_parameter.to_i + paired.to_i +
          (temperature ? sizeof<u2> : 1 + (num_colours + has_background.to_i) * sizeof<shared_values::rgb>))
      has_parameter:
        value: temperature or paired or (enabled == 1 and not first and effect <= 5)
      has_background:
        value: enabled == 1 and not first and effect == 8
      temperature:
        value: 'enabled == 1 and effect == (first ? 1 : 15)'
      paired:
        value: enabled == 1 and not first and (effect == 7 or effect == 10 or effect == 11)
