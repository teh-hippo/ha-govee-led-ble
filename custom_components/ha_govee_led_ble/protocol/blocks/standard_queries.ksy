meta:
  id: standard_queries
  title: Standard "aa" status-query frame
  endian: le
  imports:
    - video_settings
    - dreamview
    - power_on
doc: |
  20-byte status query. The final byte is the XOR of bytes 0 through 18.
  This root is the shape the shared writer builds. Importing it grants nothing:
  each SKU schema declares which domains it may query.
seq:
  - id: header
    contents: [0xaa]
  - id: domain
    type: u1
    enum: domain
  - id: body
    size: 17
    type:
      switch-on: domain
      cases:
        'domain::power': zero_body
        'domain::projection': zero_body
        'domain::brightness': zero_body
        'domain::brightness_mode': zero_body
        'domain::scene_groups': zero_body
        'domain::colour_mode': colour_mode_query_body
        'domain::firmware': zero_body
        'domain::hardware': hardware_query_body
        'domain::current_limit': zero_body
        'domain::configured_strings': zero_body
        'domain::wifi_hardware': zero_body
        'domain::wifi_firmware': zero_body
        'domain::protocol_id': zero_body
        'domain::physical_ic_count': zero_body
        'domain::power_on_behaviour': power_on::query_body
        'domain::strip_direction': zero_body
        'domain::curtain_direction': zero_body
        'domain::camera_position': zero_body
        'domain::camera_status': zero_body
        'domain::parts': zero_body
        'domain::indexed_parts': zero_body
        'domain::source_parts': zero_body
        'domain::gradual': zero_body
        'domain::remote_pairing': zero_body
        'domain::logo': zero_body
        'domain::gradual_14': zero_body
        'domain::relative_brightness': video_settings::relative_brightness_query
        'domain::display_setting': video_settings::display_setting_query
        'domain::dreamview_members': zero_body
        'domain::dreamview_brightness': zero_body
        'domain::dreamview_saturation': zero_body
        'domain::dreamview_sample': zero_body
        'domain::dreamview_sound': zero_body
        'domain::dreamview': zero_body
        'domain::dreamview_module': dreamview::module_query
        'domain::segments': segment_query_body(255)
        'domain::colour_segments': segment_query_body(255)
  - id: checksum
    type: u1
enums:
  colour_request:
    0: unflagged
    1: flagged
  domain:
    0x01: power
    0x04: brightness
    0x05: colour_mode
    0x06: firmware
    0x07: hardware
    0x0e: current_limit
    0x0f: configured_strings
    0x14: gradual_14
    0x20: wifi_hardware
    0x21: wifi_firmware
    0x30: strip_direction
    0x34: projection
    0x31: camera_position
    0x32: camera_status
    0x33: parts
    0x36: indexed_parts
    0x39: curtain_direction
    0x40: physical_ic_count
    0x41: power_on_behaviour
    0x42: source_parts
    0x43: dreamview_members
    0x45: brightness_mode
    0x48: scene_groups
    0x50: dreamview_brightness
    0x51: dreamview_saturation
    0x52: dreamview_sample
    0x53: dreamview_sound
    0x54: dreamview
    0x60: dreamview_module
    0x72: preset_count
    0x73: preset_colours
    0x74: preset_scenes
    0x7b: lamp_presets
    0xa2: colour_segments
    0xa3: gradual
    0xa4: remote_pairing
    0xa5: segments
    0xa6: logo
    0xa7: installation_direction
    0xa9: display_setting
    0xae: relative_brightness
    0xef: protocol_id
    0xba: low_blue_light
types:
  zero_body:
    seq:
      - id: zeros
        type: u1
        valid: 0
        repeat: eos
  colour_mode_query_body:
    seq:
      - id: selector
        type: u1
        enum: colour_request
        valid:
          in-enum: true
      - id: zeros
        type: u1
        valid: 0
        repeat: eos
  hardware_query_body:
    seq:
      - id: selector
        contents: [0x03]
      - id: zeros
        type: u1
        valid: 0
        repeat: eos
  segment_query_body:
    doc: Selects one of the model's segment reply groups.
    params:
      - id: group_count
        type: u1
    seq:
      - id: group
        type: u1
        valid:
          min: 1
          max: group_count
      - id: zeros
        type: u1
        valid: 0
        repeat: eos
