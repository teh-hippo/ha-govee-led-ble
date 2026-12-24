meta:
  id: effect_bodies
  title: Uploaded effect bodies
  endian: le
  bit-endian: be
  imports:
    - shared_values
    - selectors
doc: |
  Bodies carried by an A3 upload after its header and subtype byte. Importing this
  block grants nothing; each SKU schema maps upload subtypes to the bodies it accepts.
types:
  ripple_catalogue:
    seq:
      - id: marker
        contents: [0x51]
      - id: len_side
        type: u2be
      - id: side
        type: compose_scene
        size: len_side
      - id: len_top
        type: u2be
      - id: top
        type: ripple_section
        size: len_top
  ripple_upload:
    seq:
      - id: len_side
        type: u2be
      - id: side
        type: layered_effect
        size: len_side
      - id: len_top
        type: u2be
      - id: top
        type: ripple_section
        size: len_top
      - id: padding
        type: u1
        valid: 0
        repeat: eos
  ripple_section:
    seq:
      - id: num_records
        type: u1
      - id: records
        type: ripple_record
        repeat: expr
        repeat-expr: num_records
      - id: suffix
        size-eos: true
  ripple_record:
    seq:
      - id: len_body
        type: u1
      - id: body
        type: ripple_parameters
        size: len_body
  ripple_parameters:
    seq:
      - id: effect
        type: u1
      - id: duration
        type: u2be
      - id: movement_speed
        type: u1
      - id: movement
        type: u1
      - id: colour_mode
        type: u1
      - id: colour_speed
        type: u1
      - id: suffix
        size-eos: true
  compose_scene:
    seq:
      - id: marker
        contents: [0x0a]
      - id: body
        type: layered_effect
        size-eos: true
  layered_effect:
    instances:
      header_size:
        value: sizeof<u1>
    doc: >
      Layer-record container used by type-2 catalogue scenes and by Workshop uploads.
      Both use upload subtype 2.
    seq:
      - id: num_records
        type: u1
      - id: records
        type: layer_record
        repeat: expr
        repeat-expr: num_records
      - id: padding
        type: u1
        valid: 0
        repeat: eos
  layer_record:
    instances:
      encoded_size:
        value: sizeof<u1> + len_body
    seq:
      - id: len_body
        type: u1
      - id: body
        type: shared_values::effect_layer
        size: len_body
  graffiti_scene:
    doc: Type-3 catalogue scene, including the two bytes omitted from its upload.
    seq:
      - id: header
        type: graffiti_scene_header
        size: 2
      - id: body
        type: graffiti_scene_body
        size-eos: true
  graffiti_scene_header:
    seq:
      - id: version
        type: u1
        valid: 1
      - id: unknown
        type: u1
  graffiti_scene_body:
    seq:
      - id: unknown_header
        size: 6
      - id: num_records
        type: u1
      - id: records
        type: graffiti_scene_record
        repeat: expr
        repeat-expr: num_records
      - id: trailing
        size-eos: true
  graffiti_scene_record:
    doc: >
      The reference checks each record's length byte but does not check the end
      of the final record. Keep the remaining bytes when its length overruns.
    seq:
      - id: len_data
        type: u1
      - id: data
        size: '(len_data + 3 < _io.size - _io.pos) ? len_data + 3 : _io.size - _io.pos'
  palette_scene:
    doc: Type-1 catalogue scene body (upload subtype 1).
    seq:
      - id: brightness_flag
        type: b1
      - id: layout
        type: b3
        doc: >
          Packed colour stride, layout and brightness flag. Layout 1 is present in
          historical cross-SKU data, including stride-5 inline records on
          downlight/backlight catalogues, while a crafted 0x93 body was acknowledged
          without replacing the active layout-0 body. Layout-1 support is therefore
          rejected rather than inferred from parser structure.
      - id: unknown_flag
        type: b1
      - id: colour_stride
        type: b3
        valid:
          expr: 'layout <= 1 and (colour_stride == 3 or (layout == 1 and colour_stride == 5))'
      - id: num_steps
        type: u1
      - id: steps
        type:
          switch-on: layout
          cases:
            0: palette_step
            1: palette_step_inline_colour
        repeat: expr
        repeat-expr: num_steps
      - id: num_palette
        type: u1
        if: layout == 0
      - id: palette
        type: shared_values::rgb
        repeat: expr
        repeat-expr: num_palette
        if: layout == 0
      - id: padding
        type: u1
        valid: 0
        repeat: eos
  palette_step:
    seq:
      - id: colour
        type: shared_values::rgb
      - id: value
        type: u2
  palette_step_inline_colour:
    seq:
      - id: param
        type: palette_step
      - id: colour
        type: shared_values::rgb
      - id: unknown_extra
        type: u2
        if: _parent.colour_stride == 5
  music_body:
    doc: >
      Music companion body (upload subtype 0x41). Preset bytes and the
      palette-relative layout are evidenced; the per-mode tail field names are
      reconstructed. A structurally valid alternative palette or tail does not
      qualify model-specific bounds, defaults, style, companion values or physical
      IC geometry.
    seq:
      - id: mode
        type: u1
        enum: selectors::music_mode
      - id: num_palette
        type: u1
      - id: palette
        type: shared_values::rgb
        repeat: expr
        repeat-expr: num_palette
      - id: tail
        size: tail_len
        type:
          switch-on: mode
          cases:
            'selectors::music_mode::energetic': energetic_tail
            'selectors::music_mode::bloom': bloom_tail
            'selectors::music_mode::shiny': shiny_tail
            'selectors::music_mode::separation': separation_tail
            'selectors::music_mode::hopping': hopping_tail
            'selectors::music_mode::piano_keys': piano_keys_tail
            'selectors::music_mode::piano_keys_alternate': piano_keys_tail
            'selectors::music_mode::fountain': fountain_tail
            'selectors::music_mode::day_and_night': day_and_night_tail
            'selectors::music_mode::sprawl': sprawl_tail
      - id: padding
        type: u1
        valid: 0
        repeat: eos
    instances:
      encoded_size:
        value: 2 + num_palette * sizeof<shared_values::rgb> + tail_len + padding.size
      tail_len:
        value: >-
          mode == selectors::music_mode::hopping ? sizeof<hopping_tail> :
          (mode == selectors::music_mode::piano_keys or mode == selectors::music_mode::piano_keys_alternate) ? sizeof<piano_keys_tail> :
          mode == selectors::music_mode::fountain ? sizeof<fountain_tail> :
          mode == selectors::music_mode::separation ? sizeof<separation_tail> :
          mode == selectors::music_mode::shiny ? sizeof<shiny_tail> :
          mode == selectors::music_mode::day_and_night ? sizeof<day_and_night_tail> :
          mode == selectors::music_mode::energetic ? sizeof<energetic_tail> :
          mode == selectors::music_mode::bloom ? sizeof<bloom_tail> :
          mode == selectors::music_mode::sprawl ? sizeof<sprawl_tail> : 0
  energetic_tail:
    doc: 'The fixed colour is truncated to the low byte of its packed RGB value.'
    seq:
      - id: fixed_colour
        type: u1
      - id: colour_low_byte
        type: u1
  bloom_tail:
    doc: 'Bloom tail; explicit styles set both speeds. Variable no-rhythm speed is reconstructed.'
    seq:
      - id: no_rhythm_speed
        type: u1
      - id: rhythm_speed
        type: u1
  shiny_tail:
    doc: 'Shiny tail: minimum brightness, maximum brightness and speed (speed reconstructed).'
    seq:
      - id: minimum_brightness
        type: u1
      - id: maximum_brightness
        type: u1
      - id: speed
        type: u1
  separation_tail:
    doc: 'Separation tail; gradient speed depends on physical IC count.'
    seq:
      - id: point
        type: u1
      - id: gradient
        type: u1
      - id: speed
        type: u1
  hopping_tail:
    doc: 'Hopping tail: background RGB, relative brightness, speed and piece bounds (speed and piece ranges reconstructed).'
    seq:
      - id: background
        type: shared_values::rgb
      - id: rel_brightness
        type: u1
      - id: speed
        type: u1
      - id: piece_length_min
        type: u1
      - id: piece_length_max
        type: u1
      - id: piece_count_min
        type: u1
      - id: piece_count_max
        type: u1
  piano_keys_tail:
    doc: 'Piano Keys tail; off_maximum = max(off_minimum, key_count / 2). Speed and off-minimum are reconstructed.'
    seq:
      - id: gradient
        type: u1
      - id: key_count
        type: u1
      - id: speed
        type: u1
      - id: off_minimum
        type: u1
      - id: off_maximum
        type: u1
  fountain_tail:
    doc: 'Fountain tail: start point, piece length (reconstructed), piece count and speed.'
    seq:
      - id: start_point
        type: u1
      - id: piece_len
        type: u1
      - id: piece_num
        type: u1
      - id: speed
        type: u1
        doc: |
          A 0x10/0x50/0x10/0x50 comparison established a visible speed difference
          and return to baseline. 0x50 is used below 30 physical ICs; that
          threshold and alternative geometry remain unqualified. Extreme 0xf0
          changed fill density, not evidence of linear speed scaling.
  day_and_night_tail:
    doc: 'Day and Night tail; piece count is not logical segment count.'
    seq:
      - id: piece_count
        type: u1
      - id: speed
        type: u1
      - id: gradient
        type: u1
  sprawl_tail:
    seq:
      - id: start_point
        type: u1
        enum: music_start_point
        valid:
          in-enum: true
  paint_diy:
    doc: Painted DIY body (upload subtype 3).
    seq:
      - id: effect
        type: u1
        enum: paint_effect
      - id: speed
        type: u1
      - id: brightness
        type: u1
      - id: background
        type: shared_values::rgb
      - id: num_groups
        type: u1
      - id: groups
        type: paint_group
        repeat: expr
        repeat-expr: num_groups
      - id: padding
        type: u1
        valid: 0
        repeat: eos
  paint_group:
    seq:
      - id: num_segment_indices
        type: u1
      - id: fill
        type: shared_values::rgb
      - id: segment_indices
        type: u1
        repeat: expr
        repeat-expr: num_segment_indices
  early_palette:
    params:
      - id: allowed
        type: u1
        enum: destination_policy
    seq:
      - id: destination
        type: u1
        valid:
          expr: >-
            _ == diy_destination::fixed.to_i or allowed == destination_policy::unrestricted or
            (allowed == destination_policy::numbered and _ >= 1 and _ <= 240)
      - id: body
        type: palette_diy
  palette_diy:
    doc: Single-family (family != 0xff) and combined-family DIY bodies (upload subtype 4).
    seq:
      - id: family
        type: u1
        enum: diy_family
      - id: body
        type:
          switch-on: family
          cases:
            'diy_family::combined': combined_diy
            'diy_family::strike': strike_diy
            _: single_diy
  diy_palette:
    seq:
      - id: colours
        type: shared_values::rgb
        repeat: eos
  family_variant:
    seq:
      - id: family
        type: u1
      - id: variant
        type: u1
  single_diy:
    seq:
      - id: variant
        type: u1
      - id: speed
        type: u1
      - id: len_palette
        type: u1
        valid:
          expr: _ % 3 == 0
      - id: palette
        type: diy_palette
        size: len_palette
      - id: padding
        type: u1
        valid: 0
        repeat: eos
  strike_diy:
    seq:
      - id: speed
        type: u1
        valid:
          max: 100
      - id: len_palette
        type: u1
        valid:
          expr: _ % 3 == 0 and _ <= 24
      - id: palette
        type: diy_palette
        size: len_palette
      - id: parameter_min
        type: u1
        valid: 20
      - id: parameter_max
        type: u1
        valid: 80
      - id: padding
        type: u1
        valid: 0
        repeat: eos
  combined_diy:
    seq:
      - id: variant
        type: u1
      - id: speed
        type: u1
      - id: len_palette
        type: u1
        valid:
          expr: _ % 3 == 0
      - id: palette
        type: diy_palette
        size: len_palette
      - id: seqlen
        type: u1
        valid:
          expr: _ % 2 == 0
      - id: pairs
        type: family_variant
        repeat: expr
        repeat-expr: seqlen / 2
      - id: padding
        type: u1
        valid: 0
        repeat: eos
enums:
  curtain_marker:
    0x18: picture
    0x19: animation
  destination_policy:
    0: fixed
    1: numbered
    2: unrestricted
  diy_destination:
    0xfe: fixed
  diy_family:
    0xff: combined
    0x8c: strike
  upload_subtype:
    0x01: palette_scene
    0x02: layered_effect
    0x03: paint_diy
    0x04: palette_diy
    0x07: graffiti_scene
    0x0a: compose_scene
    0x0b: lamp_presets
    0x41: music_body
    0x53: curtain_picture
    0x54: curtain_animation
    0x56: section_palette
    0x58: native_layers
    0x5a: ripple_scene
    0x62: grouped_effect
    0xa4: scene_group
  paint_effect:
    0x02: cycle
    0x09: clockwise
    0x0a: counter_clockwise
    0x0f: twinkle
    0x13: gradient
    0x14: breathe
  music_start_point:
    0: up
    1: out
    2: down
