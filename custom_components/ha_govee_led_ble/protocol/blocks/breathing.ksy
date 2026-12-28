meta:
  id: breathing
  title: Guided breathing light
  endian: le
  imports:
    - shared_values
doc: |
  A programme of inhale, hold and exhale lights, uploaded whole and then started. The lamp plays it by itself
  for the stated number of rounds. This is what the shared writer builds. Importing it grants nothing:
  each SKU schema declares which programmes and reports it accepts.
enums:
  programme_code:
    1: relaxing
    2: balance
    3: focus
    4: quick
  step_kind:
    1: inhale
    2: hold
    3: exhale
types:
  upload:
    doc: The programme, then zero padding to whole frames.
    seq:
      - id: len_programme
        type: u2
      - id: programme
        type: programme
        size: len_programme
      - id: padding
        type: u1
        valid: 0
        repeat: eos
  programme:
    seq:
      - id: brightness
        type: u1
        valid:
          min: 20
          max: 100
      - id: rounds
        type: u2
      - id: unknown_first
        type: u1
        valid: 10
      - id: keeps_light_on
        type: u1
        valid:
          max: 1
      - id: unknown_second
        type: u1
        valid: 1
      - id: code
        type: u1
        enum: programme_code
        valid:
          in-enum: true
      - id: num_steps
        type: u1
      - id: steps
        type: step_record
        repeat: expr
        repeat-expr: num_steps
  step_record:
    seq:
      - id: len_step
        type: u2
      - id: step
        type: step
        size: len_step
  step:
    seq:
      - id: kind
        type: u1
        enum: step_kind
        valid:
          in-enum: true
      - id: seconds
        type: u1
      - id: unknown_head
        type: u1
        valid: 0
        repeat: expr
        repeat-expr: 2
      - id: num_colours
        type: u1
      - id: colours
        type: shared_values::rgb
        repeat: expr
        repeat-expr: num_colours
      - id: unknown_tail
        type: u1
        valid: 0
        repeat: expr
        repeat-expr: 5
