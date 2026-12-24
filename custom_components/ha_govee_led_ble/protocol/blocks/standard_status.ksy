meta:
  id: standard_status
  title: Standard "aa" status-reply bodies
  endian: le
  imports:
    - power_on
    - scene_groups
    - selectors
    - shared_values
doc: |
  Reply bodies for the standard status domains. Read-only, so there is no writer.
  Each SKU schema declares which domains its reply frame accepts.
enums:
  domain:
    0x01: power
    0x04: brightness
    0x05: colour_mode
    0x06: firmware
    0x07: hardware
    0x0e: current_limit  # current_limit_body
    0x0f: configured_strings
    0x14: gradual_early  # flag_body, as gradual
    0x20: wifi_hardware  # version_body
    0x21: wifi_firmware  # version_body
    0x30: strip_direction  # camera_controls bodies
    0x31: camera_position
    0x32: camera_status
    0x33: parts
    0x36: indexed_parts
    0x39: curtain_direction
    0x40: physical_ic_count
    0x41: power_on_behaviour  # power_on::reply_body
    0x42: source_parts
    0x43: dreamview_members  # dreamview bodies
    0x45: brightness_mode  # brightness_mode_body
    0x48: scene_groups  # scene_groups::geometry
    0x50: dreamview_brightness
    0x51: dreamview_saturation
    0x52: dreamview_sample
    0x53: dreamview_sound
    0x54: dreamview
    0x60: dreamview_module
    0xa2: colour_segments
    0xa3: gradual
    0xa5: segments
    0xa6: logo
    0xa9: display_setting
    0xae: relative_brightness
    0xba: low_blue_light
    0xef: protocol_id
  colour_mode:
    0x00: video
    0x02: legacy_static
    0x03: single_music
    0x0b: early_static
    0x14: big_endian_static
    0x0c: early_music
    0x0d: whole_static
    0x0e: styled_music
    0x15: static
    0x04: scene
    0x0a: diy
    0x0f: rhythm_flag_music
    0x11: masked_music
    0x13: music
    0x16: music_indicator
    0x47: scene_groups
types:
  rgb_mode:
    seq:
      - id: selector
        type: u1
        valid:
          any-of: [0x02, 0x03, 0x04, 0x0a, 0x0b, 0x0c, 0x0d, 0x0e, 0x11, 0x13, 0x14, 0x15]
    instances:
      colour_only:
        value: selector == 0x0b
      mode:
        value: |
          selector == 0x02 or selector == 0x0b or selector == 0x0d or selector == 0x15 ? colour_mode::whole_static :
          selector == 0x14 ? colour_mode::big_endian_static :
          selector == 0x04 ? colour_mode::scene :
          selector == 0x0a ? colour_mode::diy : colour_mode::music
  rgb_music_reply:
    doc: The controller, not the selector, determines the meaning of the first byte and the colour offset.
    seq:
      - id: code_or_flag
        type: u1
      - id: sensitivity
        type: u1
    instances:
      single_rgb:
        pos: 2
        type: shared_values::rgb
        if: code_or_flag != 0
      styled:
        pos: 2
        type: fixed_music_colour
      style:
        pos: 2
        type: u1
      picker:
        pos: 3
        type: fixed_music_colour
  fixed_music_colour:
    seq:
      - id: enabled
        type: u1
      - id: rgb
        type: shared_values::rgb
        if: enabled != 0
  selectable_colour_reply:
    doc: The resolved controller selects the layout, not the mode tag.
    instances:
      flagged:
        pos: 0
        type: flagged_reply
      signed_kelvin:
        pos: 0
        type: signed_kelvin_reply
  flagged_reply:
    seq:
      - id: rgb
        type: shared_values::rgb
      - id: kelvin_flag
        type: u1
      - id: companion
        type: shared_values::rgb
      - id: unknown_tail
        size-eos: true
    instances:
      is_kelvin:
        value: kelvin_flag == 1
  signed_kelvin_reply:
    seq:
      - id: rgb
        type: shared_values::rgb
      - id: kelvin
        type: s2be
      - id: companion
        type: shared_values::rgb
      - id: unknown_tail
        size-eos: true
  strip_static_reply:
    seq:
      - id: gradual
        type: u1
      - id: kelvin
        type: s2be
      - id: unknown_tail
        size-eos: true
  static_indicator:
    doc: The mode is static but the reply does not supply a colour.
    seq:
      - id: unknown_tail
        size-eos: true
  relative_brightness_reply:
    doc: Four visible edges and two retained slots, regardless of the reported count.
    seq:
      - id: selector
        contents: [0x01]
      - id: reported_count
        type: u1
      - id: edges
        type: s1
        repeat: expr
        repeat-expr: 4
      - id: retained_edge_pair
        size: 2
      - id: unknown_tail
        size-eos: true
    instances:
      num_edges:
        value: 'reported_count == 6 ? 6 : 4'
  short_music_reply:
    seq:
      - id: mode_id
        type: u1
      - id: raw_sensitivity
        type: u1
      - id: unknown_tail
        size-eos: true
    instances:
      reported_sensitivity:
        value: 'raw_sensitivity > 99 ? 99 : raw_sensitivity'
  panel_music_reply:
    doc: Reply style belongs to selector 4, not the selector used for styled writes.
    seq:
      - id: mode_id
        type: u1
        enum: selectors::music_mode
      - id: raw_sensitivity
        type: u1
      - id: style
        type: u1
        if: mode_id == selectors::music_mode::spectrum
      - id: has_fixed_colour
        type: u1
        if: has_colour_flag
      - id: rgb
        type: shared_values::rgb
        if: has_colour_flag and has_fixed_colour != 0
      - id: unknown_tail
        size-eos: true
    instances:
      sensitivity:
        value: 'raw_sensitivity > 99 ? 99 : raw_sensitivity'
      has_colour_flag:
        value: >-
          mode_id != selectors::music_mode::separation and mode_id != selectors::music_mode::skittles and
          mode_id != selectors::music_mode::candy_crush and mode_id != selectors::music_mode::fusion and
          mode_id != selectors::music_mode::torch and mode_id != selectors::music_mode::shiny_palette
  outdoor_music_reply:
    doc: Only spectrum includes a style. Combined reports can stop after the programme or sensitivity.
    params:
      - id: permanent
        type: bool
    seq:
      - id: mode_id
        type: u1
      - id: raw_sensitivity
        type: u1
        if: not _io.eof
      - id: style
        type: u1
        if: mode_id == 4 and not _io.eof
      - id: has_fixed_colour
        type: u1
        if: not uploaded and not _io.eof
      - id: rgb
        type: shared_values::rgb
        if: not uploaded and _io.size - _io.pos >= 3 and has_fixed_colour != 0
      - id: unknown_tail
        size-eos: true
    instances:
      sensitivity:
        value: 'raw_sensitivity > 99 ? 99 : raw_sensitivity'
        if: _io.size >= 2
      uploaded:
        value: permanent and (mode_id == 49 or mode_id == 71 or mode_id == 72 or mode_id == 81 or mode_id == 113)
  styled_music_reply:
    params:
      - id: short_uploads
        type: bool
    seq:
      - id: mode_id
        type: u1
      - id: raw_sensitivity
        type: u1
      - id: style
        type: u1
        if: not uploaded
      - id: has_fixed_colour
        type: u1
        if: not uploaded
      - id: rgb
        type: shared_values::rgb
        if: not uploaded and has_fixed_colour != 0
      - id: unknown_tail
        size-eos: true
    instances:
      sensitivity:
        value: 'raw_sensitivity > 99 ? 99 : raw_sensitivity'
      uploaded:
        value: short_uploads and mode_id >= 48 and mode_id <= 55
  plain_music_reply:
    doc: Codes 1 and 2 carry a colour.  Nothing reports whether the others use one.
    seq:
      - id: mode_id
        type: u1
      - id: raw_sensitivity
        type: u1
      - id: rgb
        type: shared_values::rgb
        if: has_rgb
      - id: unknown_tail
        size-eos: true
    instances:
      sensitivity:
        value: 'raw_sensitivity > 99 ? 99 : raw_sensitivity'
      has_rgb:
        value: mode_id == 1 or mode_id == 2
  strip_music_reply:
    doc: >
      Early mode codes 16, 18 and 19 carry no style. Uploaded modes start at 48 and report only the mode and sensitivity.
    seq:
      - id: mode_id
        type: u1
      - id: raw_sensitivity
        type: u1
      - id: style
        type: u1
        if: not uploaded and mode_id != 16 and mode_id != 18 and mode_id != 19
      - id: has_fixed_colour
        type: u1
        if: not uploaded
      - id: rgb
        type: shared_values::rgb
        if: not uploaded and has_fixed_colour != 0
      - id: unknown_tail
        size-eos: true
    instances:
      sensitivity:
        value: 'raw_sensitivity > 99 ? 99 : raw_sensitivity'
      uploaded:
        value: mode_id >= 48
  bar_music_reply:
    doc: Uploaded modes 73, 80, 81 and 82 report only the mode and sensitivity.  The others report a colour for each bar.
    params:
      - id: early
        type: bool
    seq:
      - id: mode_id
        type: u1
      - id: raw_sensitivity
        type: u1
      - id: style
        type: u1
        if: mode_id == 3 or (early and mode_id == 5)
      - id: has_fixed_colour
        type: u1
        if: not uploaded
      - id: bar_colours
        type: shared_values::rgb
        repeat: expr
        repeat-expr: 2
        if: not uploaded
      - id: unknown_tail
        size-eos: true
    instances:
      sensitivity:
        value: 'raw_sensitivity > 99 ? 99 : raw_sensitivity'
      uploaded:
        value: mode_id == 73 or (mode_id >= 80 and mode_id <= 82)
  floor_music_reply:
    doc: Older standalone readers take a colour flag even on codes that later readers treat as uploaded.
    seq:
      - id: mode_id
        type: u1
        enum: selectors::rhythm_flag_music_mode
        if: not _io.eof
      - id: raw_sensitivity
        type: u1
        if: not _io.eof
      - id: style
        type: u1
        if: not _io.eof and mode_id == selectors::rhythm_flag_music_mode::rhythm
      - id: has_fixed_colour
        type: u1
        if: not _io.eof and not uploaded
      - id: rgb
        type: shared_values::rgb
        if: _io.size - _io.pos >= 3 and not uploaded and has_fixed_colour != 0
      - id: unknown_tail
        size-eos: true
    instances:
      legacy_colour:
        pos: 2
        type: floor_music_colour
        if: uploaded and _io.size >= 6
      sensitivity:
        value: 'raw_sensitivity > 99 ? 99 : raw_sensitivity'
        if: _io.size >= 2
      uploaded:
        value: >-
          mode_id == selectors::rhythm_flag_music_mode::separation or mode_id == selectors::rhythm_flag_music_mode::skittles or
          mode_id == selectors::rhythm_flag_music_mode::candy_crush or mode_id == selectors::rhythm_flag_music_mode::fusion or
          mode_id == selectors::rhythm_flag_music_mode::torch or mode_id == selectors::rhythm_flag_music_mode::shiny
  floor_music_colour:
    seq:
      - id: has_fixed_colour
        type: u1
      - id: rgb
        type: shared_values::rgb
        if: has_fixed_colour != 0
  rhythm_style_music_reply:
    doc: Only rhythm reports a style. Even uploaded modes carry the fixed-colour flag.
    seq:
      - id: mode_id
        type: u1
        enum: selectors::music_mode
      - id: raw_sensitivity
        type: u1
      - id: style
        type: u1
        if: mode_id == selectors::music_mode::rhythm
      - id: has_fixed_colour
        type: u1
      - id: rgb
        type: shared_values::rgb
        if: has_fixed_colour != 0
    instances:
      sensitivity:
        value: 'raw_sensitivity > 99 ? 99 : raw_sensitivity'
  low_blue_light_body:
    seq:
      - id: method
        type: u1
      - id: enabled
        type: u1
      - id: red
        type: u1
      - id: green
        type: u1
      - id: blue
        type: u1
      - id: unknown_tail
        size-eos: true
  diy_mode:
    doc: The reference reads a signed number. Keep its unsigned wire identity for comparison with outgoing selectors.
    seq:
      - id: signed_code
        type: s2le
      - id: unknown_tail
        size-eos: true
    instances:
      code:
        value: signed_code & 0xffff
  scene_mode:
    seq:
      - id: scene_id
        type: u2le
      - id: unknown_tail
        size-eos: true
