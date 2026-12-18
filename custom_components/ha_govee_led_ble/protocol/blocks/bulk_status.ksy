meta:
  id: bulk_status
  title: Indexed bulk device observations
  endian: le
  imports:
    - shared_values
    - lamp_reports
    - segment_page
    - power_on
    - standard_status
doc: |
  Indexed AC03 replies carry length-delimited records. The first frame declares
  the frame count and final payload size; the final continuation uses index FF.
  Unknown records, unused flag bits and tails stay opaque.
seq:
  - id: header
    contents: [0xac]
  - id: body
    type: frame_body
  - id: checksum
    type: u1
enums:
  domain:
    0x01: power
    0x04: brightness
    0x05: colour_mode
    0x07: device_info
    0x11: sleep
    0x12: wake
    0x23: timers
    0x2c: source_mode
    0xa5: segments
    0x30: parts
    0x36: indexed_parts
    0x40: physical_ic_count
    0x41: power_on_behaviour
    0x42: source_parts
    0xa3: gradual
  mode:
    0x04: scene
    0x0a: diy
    0x0d: whole_static
    0x13: music
    0x15: static
  device_info_kind:
    0x10: ble
    0x11: wifi
types:
  frame_body:
    seq:
      - id: index
        type: u1
      - id: body
        size: 17
        type:
          switch-on: index
          cases:
            0: first_frame
  first_frame:
    seq:
      - id: frame_count
        type: u2
      - id: final_size
        type: u1
      - id: command
        contents: [0x03]
      - id: discriminator
        contents: [0x00]
      - id: payload
        size: 12
  device_info_body:
    seq:
      - id: selector
        type: u1
        enum: device_info_kind
      - id: detail
        size-eos: true
        type:
          switch-on: selector
          cases:
            'device_info_kind::ble': ble_info
            'device_info_kind::wifi': wifi_info
  ble_info:
    seq:
      - id: device_id
        size: 8
      - id: firmware
        type: version_triplet
      - id: hardware
        type: version_triplet
      - id: dsp
        type: u2
  wifi_info:
    seq:
      - id: mac
        size: 6
      - id: firmware
        type: version_triplet
      - id: hardware
        type: version_triplet
  version_triplet:
    seq:
      - id: major
        type: s1
      - id: minor
        type: s1
      - id: patch
        type: s1
  query:
    seq:
      - id: header
        contents: [0xac]
      - id: body
        type: query_body
      - id: checksum
        type: u1
  query_body:
    instances:
      capacity:
        value: 16
    seq:
      - id: command
        contents: [0x03]
      - id: num_domains
        type: u1
        valid:
          max: capacity
      - id: domains
        type: u1
        enum: domain
        valid:
          in-enum: true
        repeat: expr
        repeat-expr: num_domains
      - id: padding
        size: capacity - num_domains
  touch_key_query:
    seq:
      - id: header
        contents: [0xac]
      - id: body
        type: touch_key_query_body
      - id: checksum
        type: u1
  touch_key_query_body:
    seq:
      - id: command
        contents: [0x03, 0x07]
      - id: domains
        contents: [0x42, 0x36, 0x7a, 0x71, 0x79, 0xa5, 0x41]
      - id: padding
        size: 9
  record:
    params:
      - id: segment_count
        type: u1
      - id: group_size
        type: u1
    seq:
      - id: domain
        type: u1
        enum: domain
      - id: length
        type: u1
      - id: body
        size: length
        type:
          switch-on: domain
          cases:
            'domain::power': power_body
            'domain::brightness': brightness_body
            'domain::colour_mode': mode_body
            'domain::parts': parts_body
            'domain::power_on_behaviour': power_on::reply_body
            'domain::gradual': flag_body
            'domain::segments': segments_body(segment_count, group_size)
  touch_key_body:
    seq:
      - id: other_flags
        size: 3
      - id: flags
        type: u1
      - id: tail
        size-eos: true
    instances:
      enabled:
        value: (flags & 0x80) != 0
  flag_body:
    seq:
      - id: value
        type: u1
      - id: unknown_tail
        size-eos: true
  power_body:
    seq:
      - id: is_on
        type: u1
      - id: unknown_tail
        size-eos: true
  brightness_body:
    seq:
      - id: percent
        type: u1
      - id: unknown_tail
        size-eos: true
  mode_body:
    seq:
      - id: mode
        type: u1
        enum: mode
      - id: mode_body
        size-eos: true
        type:
          switch-on: mode
          cases:
            'mode::scene': standard_status::scene_mode
            'mode::diy': standard_status::diy_mode
            'mode::music': music_body
            'mode::static': static_body
            'mode::whole_static': colour_body
  music_body:
    seq:
      - id: mode_id
        type: u1
        if: not _io.eof
      - id: raw_sensitivity
        type: u1
        if: not _io.eof
      - id: unknown_tail
        size-eos: true
  static_body:
    seq:
      - id: unknown_flag
        type: u1
      - id: kelvin
        type: u2be
      - id: unknown_tail
        size-eos: true
  colour_body:
    seq:
      - id: rgb
        type: shared_values::rgb
      - id: kelvin
        type: u2be
      - id: unknown_tail
        size-eos: true
  parts_body:
    seq:
      - id: parts
        type: lamp_reports::part_status
        repeat: eos

  segments_body:
    params:
      - id: segment_count
        type: u1
      - id: group_size
        type: u1
    seq:
      - id: group
        type: u1
        valid:
          min: 1
          max: (segment_count + group_size - 1) / group_size
      - id: segments
        type: segment_page::segment_record
        repeat: expr
        repeat-expr: 'group * group_size <= segment_count ? group_size : segment_count - (group - 1) * group_size'
      - id: unknown_tail
        size-eos: true
