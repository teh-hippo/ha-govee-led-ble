meta:
  id: grouped_effect
  title: Bulb selections with independently encoded effects
  endian: le
seq:
  - id: reserved
    contents: [0]
  - id: num_groups
    type: u1
    valid:
      min: 1
  - id: mask_size
    type: u1
    valid:
      min: 1
  - id: groups
    type: group
    repeat: expr
    repeat-expr: num_groups
types:
  group:
    seq:
      - id: mask
        size: _root.mask_size
      - id: mode
        contents: [0x0a]
      - id: unknown_extra
        type: u2
        doc: Some catalogue scenes fill this in; it is always sent as zero.
      - id: len_effect
        type: u2
        valid:
          min: 1
      - id: effect
        size: len_effect
