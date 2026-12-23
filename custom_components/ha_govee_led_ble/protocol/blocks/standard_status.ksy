meta:
  id: standard_status
  title: Standard "aa" status-reply bodies
  endian: le
  imports:
    - power_on
    - scene_groups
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
