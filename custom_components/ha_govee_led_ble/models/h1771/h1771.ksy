meta:
  id: h1771
  title: Govee H1771 BLE protocol
  imports:
    - ../../protocol/blocks/framing
    - ../../protocol/blocks/command_ack
    - ../../protocol/blocks/dual_section
    - ../../protocol/blocks/counted_palette_music
    - ../../protocol/blocks/bulk_status
    - ../../protocol/blocks/effect_bodies
    - ../../protocol/blocks/indexed_parts
    - ../../protocol/blocks/lamp_reports
    - ../../protocol/blocks/parts
    - ../../protocol/blocks/power_on
    - ../../protocol/blocks/segment_page
    - ../../protocol/blocks/selectors
    - ../../protocol/blocks/standard_commands
    - ../../protocol/blocks/standard_queries
    - ../../protocol/blocks/standard_status
    - ../../protocol/blocks/upload
doc: A table lamp that lights the room and washes the wall behind it with colour.
types:
  write:
    seq:
      - id: header
        type: u1
        enum: framing::prefix
        valid:
          any-of: [framing::prefix::command, framing::prefix::query, framing::prefix::bulk, framing::prefix::byte_index_upload]
      - id: body
        size: 18
        type:
          switch-on: header
          cases:
            'framing::prefix::bulk': bulk_status::query_body
            'framing::prefix::command': command_write
            'framing::prefix::query': status_query
            'framing::prefix::byte_index_upload': upload::frame_body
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
            'command_op::gradual': standard_commands::flag_cmd
            'command_op::power': standard_commands::power_cmd
            'command_op::brightness': standard_commands::brightness_cmd
            'command_op::multi': multi
            'command_op::indexed_enable': parts::enable
            'command_op::power_on_behaviour': power_on::setting
        valid:
          expr: 'opcode != command_op::indexed_enable or _.as<parts::enable>.part <= 1'
  multi:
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
      - id: sub_body
        size: 16
        type:
          switch-on: sub
          cases:
            'standard_commands::multi_sub::scene': selectors::scene_with_music
            'standard_commands::multi_sub::diy': saved_diy
            'standard_commands::multi_sub::music': music_selector
            'standard_commands::multi_sub::static': standard_commands::static_cmd
  music_selector:
    seq:
      - id: mode
        type: u1
        enum: counted_palette_music::backlight_mode
        valid:
          in-enum: true
      - id: sensitivity
        type: u1
      - id: padding
        type: standard_queries::zero_body
  saved_diy:
    seq:
      - id: code
        type: u2le
        valid:
          min: 1
          max: 240
      - id: padding
        type: standard_queries::zero_body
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
            - standard_queries::domain::segments
            - standard_queries::domain::firmware
            - standard_queries::domain::hardware
      - id: body
        size: 17
        type:
          switch-on: domain
          cases:
            'standard_queries::domain::power': standard_queries::zero_body
            'standard_queries::domain::brightness': standard_queries::zero_body
            'standard_queries::domain::colour_mode': mode_query
            'standard_queries::domain::segments': standard_queries::segment_query_body(1)
            'standard_queries::domain::firmware': standard_queries::zero_body
            'standard_queries::domain::hardware': standard_queries::hardware_query_body
  mode_query:
    seq:
      - id: selector
        contents: [1]
      - id: padding
        type: standard_queries::zero_body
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
          any-of: [framing::prefix::command, framing::prefix::query, framing::prefix::bulk, framing::prefix::byte_index_upload, framing::prefix::report]
      - id: body
        size: 18
        type:
          switch-on: header
          cases:
            'framing::prefix::query': status_reply(segment_count, segment_group_size)
            'framing::prefix::bulk': bulk_status::frame_body
            'framing::prefix::report': report
            'framing::prefix::byte_index_upload': upload_ack
            _: command_ack::ack(header.to_i)
      - id: checksum
        type: u1
  upload_ack:
    seq:
      - id: opcode
        type: u1
        valid:
          any-of: [0x41, 0x02, 0x58]
      - id: prefix
        type: u1
        if: opcode == 0x41 or opcode == 0x58
      - id: status
        type: u1
    instances:
      is_success:
        value: status == 0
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
            - standard_status::domain::indexed_parts
            - standard_status::domain::power
            - standard_status::domain::brightness
            - standard_status::domain::colour_mode
            - standard_status::domain::segments
            - standard_status::domain::firmware
            - standard_status::domain::hardware
      - id: body
        size: 17
        type:
          switch-on: domain
          cases:
            'standard_status::domain::indexed_parts': indexed_parts::flags(2)
            'standard_status::domain::power': power_reply
            'standard_status::domain::brightness': standard_status::brightness_body
            'standard_status::domain::colour_mode': colour_mode
            'standard_status::domain::segments': segment_page(segment_count, segment_group_size, false)
            'standard_status::domain::firmware': standard_status::version_body
            'standard_status::domain::hardware': standard_status::payload_version_body
  power_reply:
    seq:
      - id: value
        type: u1
      - id: unknown_tail
        size-eos: true
    instances:
      is_on:
        value: value == 1
  colour_mode:
    seq:
      - id: selector
        type: u1
        enum: read_mode
        valid:
          in-enum: true
      - id: mode_body
        size-eos: true
        type:
          switch-on: selector
          cases:
            'read_mode::scene': standard_status::scene_mode
            'read_mode::diy': standard_status::diy_mode
            'read_mode::observed_static': static_mode
            'read_mode::static': static_mode
            'read_mode::music': music_code
    instances:
      mode:
        value: 'selector == read_mode::observed_static ? read_mode::static : selector'
  static_mode:
    seq:
      - id: sub
        type: u1
      - id: kelvin
        type: u2be
  music_code:
    seq:
      - id: mode_id
        type: u1
      - id: sensitivity
        type: u1
  report:
    seq:
      - id: report
        type: u1
        enum: lamp_reports::report
        valid:
          any-of:
            - lamp_reports::report::brightness
            - lamp_reports::report::detail
      - id: body
        size: 17
        type:
          switch-on: report
          cases:
            'lamp_reports::report::brightness': lamp_reports::brightness
            'lamp_reports::report::detail': indexed_parts::packed_status
  upload_body:
    seq:
      - id: header
        type: upload::header
      - id: subtype
        type: u1
        enum: effect_bodies::upload_subtype
        valid:
          any-of:
            - effect_bodies::upload_subtype::layered_effect
            - effect_bodies::upload_subtype::native_layers
            - effect_bodies::upload_subtype::music_body
      - id: body
        size-eos: true
        type:
          switch-on: subtype
          cases:
            'effect_bodies::upload_subtype::layered_effect': effect_bodies::layered_effect
            'effect_bodies::upload_subtype::native_layers': native_body
            'effect_bodies::upload_subtype::music_body': counted_palette_music::backlight
  native_body:
    seq:
      - id: effect
        type: dual_section
      - id: padding
        type: standard_queries::zero_body
  bulk_payload:
    params:
      - id: segment_count
        type: u1
      - id: group_size
        type: u1
    seq:
      - id: records
        type: record(segment_count, group_size)
        repeat: eos
  record:
    params:
      - id: segment_count
        type: u1
      - id: group_size
        type: u1
    seq:
      - id: domain
        type: u1
        enum: bulk_status::domain
      - id: length
        type: u1
      - id: body
        size: length
        type:
          switch-on: domain
          cases:
            'bulk_status::domain::power': bulk_status::power_body
            'bulk_status::domain::brightness': bulk_status::brightness_body
            'bulk_status::domain::colour_mode': colour_mode
            'bulk_status::domain::indexed_parts': indexed_parts::switches
            'bulk_status::domain::power_on_behaviour': power_on::reply_body
            'bulk_status::domain::gradual': bulk_status::flag_body
            'bulk_status::domain::segments': bulk_status::segments_body(segment_count, group_size)
enums:
  read_mode:
    0x04: scene
    0x0a: diy
    0x15: observed_static
    0x0d: static
    0x13: music
  command_op:
    0x01: power
    0x04: brightness
    0x05: multi
    0x36: indexed_enable
    0x41: power_on_behaviour
    0xa3: gradual
