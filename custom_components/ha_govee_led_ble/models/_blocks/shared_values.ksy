meta:
  id: shared_values
  title: Shared Govee BLE value types
  endian: le
doc: |
  Value types reused by several blocks. Importing this block grants nothing;
  each SKU schema decides which messages may carry them.
types:
  rgb:
    seq:
      - id: red
        type: u1
      - id: green
        type: u1
      - id: blue
        type: u1
  brightness_block:
    seq:
      - id: scope_start
        type: u1
      - id: scope_end
        type: u1
      - id: order
        type: u1
        enum: brightness_order
      - id: speed
        type: u1
      - id: brightest_retention
        type: u1
      - id: darkest_retention
        type: u1
  movement:
    seq:
      - id: packed
        type: u1
      - id: interval
        type: u1
      - id: speed
        type: u1
    instances:
      enabled:
        value: '(packed & 0x10) != 0'
      enter_exit_effect:
        value: '(packed & 0x04) != 0'
      direction:
        value: 'packed & 0x03'
      unknown_flags:
        value: 'packed & 0xe8'
  effect_layer:
    seq:
      - id: applied_area
        type: u1
        doc: >
          Packed applied area. The low nibble is the zero-based area index and the high
          nibble is the area width in tenths. Width 0 is the canonical encoding
          for width 10; raw 0x00 and 0xa0 are therefore semantically full width at index
          0 but remain byte-distinct and must round-trip unchanged.
      - id: select_type
        type: u1
        enum: select_type
      - id: select_param_1
        type: u1
        doc: 'High byte of BE quantity for types 0/1; random maximum for 2; piece IC count for 3.'
      - id: select_param_2
        type: u1
        doc: 'Low byte of BE quantity for types 0/1; random minimum for 2; gap IC count for 3.'
      - id: layer_flags
        type: u1
        doc: 'High nibble brightness algorithm 0..2, low nibble brightness type 0..3.  Other values remain preserved.'
      - id: num_brightness_blocks
        type: u1
      - id: brightness_blocks
        type: brightness_block
        repeat: expr
        repeat-expr: num_brightness_blocks
      - id: direction_distribution
        type: u1
      - id: colour_speed
        type: u1
      - id: colour_retention
        type: u1
      - id: num_palette
        type: u1
      - id: palette
        type: rgb
        repeat: expr
        repeat-expr: num_palette
      - id: selected_area_movement
        type: movement
      - id: overall_movement
        type: movement
      - id: priority
        type: u1
      - id: excess
        size-eos: true
    instances:
      applied_area_width_tenths:
        value: '(applied_area & 0xf0) >> 4'
      applied_area_start_tenths:
        value: 'applied_area & 0x0f'
      direction_is_backward:
        value: '(direction_distribution & 0x80) != 0'
      distribution_method:
        value: 'direction_distribution & 0x0f'
      selection_quantity:
        value: '(select_param_1 << 8) | select_param_2'
      brightness_is_gradient:
        value: '(layer_flags & 0x02) != 0'
enums:
  colour_distribution:
    0: all
    1: individual
    2: groups
    3: gradient_groups
  brightness_order:
    0: brightest_darkest
    1: brightest_darkest_brightest
    2: darkest_brightest
    3: darkest_brightest_darkest
  select_type:
    0: segment
    1: select_ic_continuously
    2: select_ic_randomly
    3: customize_segment
