meta:
  id: h705f
  title: Govee H705F BLE protocol
  endian: le
  imports:
    - ../../protocol/blocks/framing
    - ../../protocol/blocks/standard_commands
    - ../../protocol/blocks/standard_queries
    - ../../protocol/blocks/standard_status
    - ../../protocol/blocks/lamp_reports
    - ../../protocol/blocks/segment_page
    - ../../protocol/blocks/command_ack
    - ../../protocol/blocks/upload
    - ../../protocol/blocks/effect_bodies
    - ../../protocol/blocks/counted_palette_music
    - ../../protocol/blocks/power_on
    - ../../protocol/blocks/scene_groups
    - ../../protocol/blocks/selectors
doc: >
  Govee Permanent Outdoor Lights 2 (150 ft) is a string of RGB and white lights
  for mounting along eaves. Nine strings of 12 lights form up to 27 colour
  sections. Paint addresses individual lights rather than the colour sections.
enums:
  command_op:
    0x01: power
    0x04: brightness
    0x05: multi
    0x0f: configured_strings
    0x41: power_on_behaviour
    0x45: brightness_mode
    0x46: scene_group_editor
    0x48: scene_group_layout
types:
  write:
    seq:
      - id: header
        type: u1
        enum: framing::prefix
        valid:
          any-of: [framing::prefix::command, framing::prefix::query, framing::prefix::byte_index_upload]
      - id: body
        size: 18
        type:
          switch-on: header
          cases:
            'framing::prefix::command': command_write
            'framing::prefix::query': status_query
            'framing::prefix::byte_index_upload': upload::frame_body
      - id: checksum
        type: u1
  notify:
    params:
      - id: segment_count
        type: u1
      - id: segment_group_size
        type: u1
    seq:
      - id: header
        type: u1
        enum: framing::prefix
        valid:
          any-of: [framing::prefix::query, framing::prefix::command, framing::prefix::byte_index_upload, framing::prefix::report]
      - id: body
        size: 18
        type:
          switch-on: header
          cases:
            'framing::prefix::query': status_reply(segment_count, segment_group_size)
            'framing::prefix::report': lamp_reports
            _: command_ack::ack(header.to_i)
      - id: checksum
        type: u1
  command_write:
    seq:
      - id: opcode
        type: u1
        enum: command_op
        valid:
          in-enum: true
      - id: body
        size: 17
        type:
          switch-on: opcode
          cases:
            'command_op::power': standard_commands::power_cmd
            'command_op::brightness': standard_commands::brightness_cmd
            'command_op::multi': multi_command
            'command_op::configured_strings': standard_commands::configured_strings_cmd(9)
            'command_op::power_on_behaviour': power_on::setting
            'command_op::brightness_mode': standard_commands::brightness_mode_cmd
            'command_op::scene_group_editor': scene_groups::editor
            'command_op::scene_group_layout': scene_groups::layout
  multi_command:
    seq:
      - id: sub
        type: u1
        enum: standard_commands::multi_sub
        valid:
          any-of:
            - standard_commands::multi_sub::scene
            - standard_commands::multi_sub::diy
            - standard_commands::multi_sub::music
            - standard_commands::multi_sub::static
            - standard_commands::multi_sub::scene_groups
      - id: sub_body
        size: 16
        type:
          switch-on: sub
          cases:
            'standard_commands::multi_sub::scene': selectors::scene_with_music
            'standard_commands::multi_sub::diy': selectors::diy_selector
            'standard_commands::multi_sub::music': selectors::music_selector
            'standard_commands::multi_sub::static': standard_commands::static_cmd
            'standard_commands::multi_sub::scene_groups': scene_groups::selector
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
            - standard_queries::domain::wifi_hardware
            - standard_queries::domain::wifi_firmware
            - standard_queries::domain::physical_ic_count
            - standard_queries::domain::power_on_behaviour
            - standard_queries::domain::brightness_mode
            - standard_queries::domain::scene_groups
            - standard_queries::domain::segments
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
            'standard_queries::domain::wifi_hardware': standard_queries::zero_body
            'standard_queries::domain::wifi_firmware': standard_queries::zero_body
            'standard_queries::domain::physical_ic_count': standard_queries::zero_body
            'standard_queries::domain::power_on_behaviour': standard_queries::zero_body
            'standard_queries::domain::brightness_mode': standard_queries::zero_body
            'standard_queries::domain::scene_groups': standard_queries::zero_body
            'standard_queries::domain::segments': standard_queries::segment_query_body(7)
  status_reply:
    params:
      - id: segment_count
        type: u1
      - id: segment_group_size
        type: u1
    seq:
      - id: domain
        type: u1
        enum: standard_status::domain
        valid:
          any-of:
            - standard_status::domain::power
            - standard_status::domain::brightness
            - standard_status::domain::colour_mode
            - standard_status::domain::firmware
            - standard_status::domain::hardware
            - standard_status::domain::wifi_hardware
            - standard_status::domain::wifi_firmware
            - standard_status::domain::physical_ic_count
            - standard_status::domain::power_on_behaviour
            - standard_status::domain::brightness_mode
            - standard_status::domain::scene_groups
            - standard_status::domain::segments
      - id: body
        size: 17
        type:
          switch-on: domain
          cases:
            'standard_status::domain::power': standard_status::power_body
            'standard_status::domain::brightness': standard_status::brightness_body
            'standard_status::domain::colour_mode': standard_status::colour_mode_body
            'standard_status::domain::firmware': standard_status::version_body
            'standard_status::domain::hardware': standard_status::hardware_version_body
            'standard_status::domain::wifi_hardware': standard_status::version_body
            'standard_status::domain::wifi_firmware': standard_status::version_body
            'standard_status::domain::physical_ic_count': standard_status::physical_ic_count_body
            'standard_status::domain::power_on_behaviour': power_on::reply_body
            'standard_status::domain::brightness_mode': standard_status::brightness_mode_body
            'standard_status::domain::scene_groups': scene_groups::geometry
            'standard_status::domain::segments': segment_page(segment_count, segment_group_size, false)
  upload_body:
    doc: A reassembled upload, including its zero padding to whole frames.
    seq:
      - id: header
        type: upload::header
      - id: subtype
        type: u1
        enum: effect_bodies::upload_subtype
        valid:
          any-of:
            - effect_bodies::upload_subtype::palette_scene
            - effect_bodies::upload_subtype::layered_effect
            - effect_bodies::upload_subtype::paint_diy
            - effect_bodies::upload_subtype::palette_diy
            - effect_bodies::upload_subtype::music_body
            - effect_bodies::upload_subtype::scene_group
      - id: body
        size-eos: true
        type:
          switch-on: subtype
          cases:
            'effect_bodies::upload_subtype::palette_scene': effect_bodies::palette_scene
            'effect_bodies::upload_subtype::layered_effect': effect_bodies::layered_effect
            'effect_bodies::upload_subtype::paint_diy': effect_bodies::paint_diy
            'effect_bodies::upload_subtype::palette_diy': effect_bodies::palette_diy
            'effect_bodies::upload_subtype::music_body': counted_palette_music::outdoor
            'effect_bodies::upload_subtype::scene_group': scene_groups::assignment
