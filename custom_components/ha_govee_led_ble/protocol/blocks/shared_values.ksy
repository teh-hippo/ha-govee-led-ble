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
      - id: flags
        type: movement_flags
      - id: interval
        type: u1
      - id: speed
        type: u1
  movement_flags:
    seq:
      - id: unknown_high
        type: b3
      - id: enabled
        type: b1
      - id: unknown_middle
        type: b1
      - id: enter_exit_effect
        type: b1
      - id: direction
        type: b2
  applied_area:
    doc: >
      Width 0 is the canonical encoding for width 10; 0x00 and 0xa0 are therefore both full width at
      index 0 but stay byte-distinct and must round-trip unchanged.
    seq:
      - id: width_tenths
        type: b4
      - id: start_tenths
        type: b4
        doc: Zero-based area index.
  layer_flags:
    doc: 'Brightness algorithm 0..2 and brightness type 0..3; other values are preserved.'
    seq:
      - id: brightness_algorithm
        type: b4
      - id: unknown_type_high
        type: b2
      - id: brightness_gradient
        type: b1
      - id: unknown_type_low
        type: b1
  distribution:
    seq:
      - id: backwards
        type: b1
      - id: unknown_extensions
        type: b3
      - id: method
        type: b4
        doc: A colour_distribution value; other values are preserved.
  effect_layer:
    seq:
      - id: applied_area
        type: applied_area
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
        type: layer_flags
      - id: num_brightness_blocks
        type: u1
      - id: brightness_blocks
        type: brightness_block
        repeat: expr
        repeat-expr: num_brightness_blocks
      - id: distribution
        type: distribution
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
