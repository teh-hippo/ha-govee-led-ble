meta:
  id: scene_groups
  title: Which scene plays on each group of lights
  endian: le
enums:
  limit:
    5: max_groups
types:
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
