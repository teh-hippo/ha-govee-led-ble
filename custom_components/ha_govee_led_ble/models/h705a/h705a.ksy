meta:
  id: h705a
  title: Govee H705A BLE protocol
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
doc: Permanent outdoor lights that illuminate the exterior of a house.
enums:
  command_op:
    0x01: power
    0x04: brightness
    0x05: multi
    0x0f: configured_strings
    0x42: refresh_installation
    0xa3: gradual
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
            'framing::prefix::report': report
            _: command_ack::ack(header.to_i)
      - id: checksum
        type: u1
  report:
    seq:
      - id: report
        type: u1
        enum: lamp_reports::report
        valid:
          any-of:
            - lamp_reports::report::brightness
            - lamp_reports::report::physical_ic_count
            - lamp_reports::report::detail
      - id: body
        size-eos: true
        type:
          switch-on: report
          cases:
            'lamp_reports::report::brightness': lamp_reports::brightness
            'lamp_reports::report::physical_ic_count': standard_status::physical_ic_count_body
            'lamp_reports::report::detail': lamp_reports::detail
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
            'command_op::multi': standard_commands::segmented_multi
            'command_op::configured_strings': standard_commands::configured_strings_cmd(9)
            'command_op::refresh_installation': standard_commands::refresh_installation_cmd
            'command_op::gradual': standard_commands::flag_cmd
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
            - standard_queries::domain::physical_ic_count
            - standard_queries::domain::gradual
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
            'standard_queries::domain::physical_ic_count': standard_queries::zero_body
            'standard_queries::domain::gradual': standard_queries::zero_body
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
            - standard_status::domain::physical_ic_count
            - standard_status::domain::gradual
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
            'standard_status::domain::physical_ic_count': standard_status::physical_ic_count_body
            'standard_status::domain::gradual': standard_status::flag_body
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
