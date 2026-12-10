meta:
  id: h600a
  title: Govee H600A BLE protocol
  endian: le
  imports:
    - ../../protocol/blocks/standard_commands
    - ../../protocol/blocks/standard_queries
    - ../../protocol/blocks/standard_status
    - ../../protocol/blocks/lamp_reports
    - ../../protocol/blocks/selectors
    - ../../protocol/blocks/whole_colour
    - ../../protocol/blocks/command_ack
    - ../../protocol/blocks/upload
    - ../../protocol/blocks/effect_bodies
doc: |
  Everything H600A sends and receives. Every frame is 20 bytes and ends with the
  XOR of bytes 0 through 18. `write` is every frame we may send; outgoing frames
  that do not parse with it are refused. `notify` is every frame the device sends.
  Static colour is one whole-light RGB and Kelvin body (`0x0d`). Palette scenes
  and single or combined palette DIY effects travel in A3 uploads.
types:
  write:
    seq:
      - id: header
        type: u1
        valid:
          any-of: [0x33, 0xaa, 0xa3]
      - id: body
        size: 18
        type:
          switch-on: header
          cases:
            0x33: command_write
            0xaa: status_query
            0xa3: upload::frame_body
      - id: checksum
        type: u1
  notify:
    doc: Every model's notify takes its segment count and the segment page size its rules give.
    params:
      - id: segment_count
        type: u1
      - id: segment_group_size
        type: u1
    seq:
      - id: header
        type: u1
        valid:
          any-of: [0xaa, 0x33, 0xa3, 0xee]
      - id: body
        size: 18
        type:
          switch-on: header
          cases:
            0xaa: status_reply
            0xee: lamp_reports
            _: command_ack::ack(header)
      - id: checksum
        type: u1
  command_write:
    seq:
      - id: opcode
        type: u1
        enum: standard_commands::command_op
        valid:
          any-of:
            - standard_commands::command_op::power
            - standard_commands::command_op::brightness
            - standard_commands::command_op::multi
      - id: body
        size: 17
        type:
          switch-on: opcode
          cases:
            'standard_commands::command_op::power': standard_commands::power_cmd
            'standard_commands::command_op::brightness': brightness_cmd
            'standard_commands::command_op::multi': multi
  brightness_cmd:
    seq:
      - id: percent
        type: u1
        valid:
          min: 1
          max: 100
      - id: padding
        type: u1
        valid: 0
        repeat: eos
  multi:
    seq:
      - id: sub
        type: u1
        enum: standard_commands::multi_sub
        valid:
          any-of:
            - standard_commands::multi_sub::scene
            - standard_commands::multi_sub::diy
            - standard_commands::multi_sub::whole_static
      - id: sub_body
        size: 16
        type:
          switch-on: sub
          cases:
            'standard_commands::multi_sub::scene': selectors::scene_activate
            'standard_commands::multi_sub::diy': selectors::diy_selector
            'standard_commands::multi_sub::whole_static': whole_colour::colour
  status_query:
    seq:
      - id: domain
        type: u1
        enum: standard_queries::domain
        valid:
          any-of:
            - standard_queries::domain::power
            - standard_queries::domain::brightness
            - standard_queries::domain::colour_mode
            - standard_queries::domain::firmware
            - standard_queries::domain::hardware
      - id: body
        size: 17
        type:
          switch-on: domain
          cases:
            'standard_queries::domain::power': standard_queries::zero_body
            'standard_queries::domain::brightness': standard_queries::zero_body
            'standard_queries::domain::colour_mode': standard_queries::colour_mode_query_body
            'standard_queries::domain::firmware': standard_queries::zero_body
            'standard_queries::domain::hardware': standard_queries::hardware_query_body
  status_reply:
    seq:
      - id: domain
        type: u1
        enum: reply_domain
        valid:
          in-enum: true
      - id: body
        size: 17
        type:
          switch-on: domain
          cases:
            'reply_domain::power': standard_status::power_body
            'reply_domain::brightness': standard_status::brightness_body
            'reply_domain::colour_mode': colour_mode_body
            'reply_domain::firmware': standard_status::version_body
            'reply_domain::hardware': standard_status::device_info_body
            'reply_domain::sleep': opaque
            'reply_domain::wake': opaque
            'reply_domain::wifi_mac': opaque
            'reply_domain::wifi_hardware': standard_status::version_body
            'reply_domain::wifi_firmware': standard_status::version_body
            'reply_domain::schedules': opaque
  colour_mode_body:
    seq:
      - id: mode
        type: u1
        enum: standard_status::colour_mode
        valid:
          any-of:
            - standard_status::colour_mode::scene
            - standard_status::colour_mode::diy
            - standard_status::colour_mode::whole_static
      - id: mode_body
        size: 16
        type:
          switch-on: mode
          cases:
            'standard_status::colour_mode::scene': scene_mode
            'standard_status::colour_mode::diy': selectors::diy_selector
            'standard_status::colour_mode::whole_static': standard_status::whole_static_mode
  scene_mode:
    seq:
      - id: scene_id
        type: u2le
      - id: unknown_tail
        size-eos: true
  opaque:
    seq:
      - id: unknown_body
        size-eos: true
  upload_body:
    seq:
      - id: header
        type: upload::header
      - id: subtype
        type: u1
        enum: effect_bodies::upload_subtype
        valid:
          any-of:
            - effect_bodies::upload_subtype::palette_scene
            - effect_bodies::upload_subtype::palette_diy
      - id: body
        size-eos: true
        type:
          switch-on: subtype
          cases:
            'effect_bodies::upload_subtype::palette_scene': effect_bodies::palette_scene
            'effect_bodies::upload_subtype::palette_diy': effect_bodies::palette_diy
enums:
  reply_domain:
    0x01: power
    0x04: brightness
    0x05: colour_mode
    0x06: firmware
    0x07: hardware
    0x11: sleep
    0x12: wake
    0x14: wifi_mac
    0x20: wifi_hardware
    0x21: wifi_firmware
    0x23: schedules
