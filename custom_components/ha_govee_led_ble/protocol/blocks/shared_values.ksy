meta:
  id: shared_values
  title: Shared Govee BLE value types
  endian: le
doc: |
  Value types reused by several blocks. Importing this block grants nothing;
  each SKU schema decides which messages may carry them.
instances:
  rgb_size:
    value: sizeof<rgb>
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
  quantity_selection:
    seq:
      - id: quantity
        type: u2be
  random_selection:
    seq:
      - id: maximum
        type: u1
      - id: minimum
        type: u1
  custom_selection:
    seq:
      - id: piece_ics
        type: u1
      - id: gap_ics
        type: u1
  unknown_selection:
    seq:
      - id: parameters
        size: 2
  layer_selection:
    seq:
      - id: select_type
        type: u1
        enum: select_type
      - id: parameters
        type:
          switch-on: select_type
          cases:
            'select_type::segment': quantity_selection
            'select_type::select_ic_continuously': quantity_selection
            'select_type::select_ic_randomly': random_selection
            'select_type::customize_segment': custom_selection
            _: unknown_selection
  effect_layer:
    instances:
      encoded_size:
        value: 17 + num_brightness_blocks * sizeof<brightness_block> + num_palette * sizeof<rgb> + excess.size
    seq:
      - id: applied_area
        type: applied_area
      - id: selection
        type: layer_selection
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
  drawing_mode:
    0: overlay
    1: animation
    0xff: mixed
  raster_capacity:
    5: outer
    10: middle
  bar_mask:
    0x01: left_bar
    0x10: right_bar
    0x11: both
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
