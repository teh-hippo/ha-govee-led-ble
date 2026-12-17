meta:
  id: h60b0
  title: Govee H60B0 BLE protocol
  imports:
    - ../../protocol/blocks/framing
    - ../../protocol/blocks/bulk_status
    - ../../protocol/blocks/command_ack
    - ../../protocol/blocks/counted_palette_music
    - ../../protocol/blocks/effect_bodies
    - ../../protocol/blocks/lamp_reports
    - ../../protocol/blocks/parts
    - ../../protocol/blocks/power_on
    - ../../protocol/blocks/segment_page
    - ../../protocol/blocks/selectors
    - ../../protocol/blocks/source_parts
    - ../../protocol/blocks/source_fade
    - ../../protocol/blocks/standard_commands
    - ../../protocol/blocks/standard_queries
    - ../../protocol/blocks/standard_status
    - ../../protocol/blocks/whole_colour
    - ../../protocol/blocks/upload
doc: A floor lamp that projects ripples onto the ceiling and lights the room below.
types:
  bulk_payload:
    params:
      - id: segment_count
        type: u1
      - id: group_size
        type: u1
    seq:
      - id: records
        type: bulk_record(segment_count, group_size)
        repeat: eos
  bulk_record:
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
            'bulk_status::domain::device_info': bulk_status::device_info_body
            'bulk_status::domain::power_on_behaviour': power_on::reply_body
            'bulk_status::domain::segments': segment_page(segment_count, group_size, false)
            'bulk_status::domain::source_parts': source_parts::detail
  upload_body:
    seq:
      - id: header
        type: upload::header
      - id: subtype
        type: u1
        enum: effect_bodies::upload_subtype
        valid:
          any-of:
            - effect_bodies::upload_subtype::music_body
            - effect_bodies::upload_subtype::ripple_scene
            - effect_bodies::upload_subtype::native_layers
      - id: body
        size-eos: true
        type:
          switch-on: subtype
          cases:
            'effect_bodies::upload_subtype::music_body': music_body
            'effect_bodies::upload_subtype::ripple_scene': effect_bodies::ripple_upload
            'effect_bodies::upload_subtype::native_layers': source_fade
  music_body:
    seq:
      - id: effect
        type:
          switch-on: mode
          cases:
            'counted_palette_music::side_mode::combined': counted_palette_music::side_pair
            _: counted_palette_music::side
    instances:
      mode:
        pos: 0
        type: u1
        enum: counted_palette_music::side_mode
  write:
    seq:
      - id: header
        type: u1
        enum: framing::prefix
        valid:
          any-of: [framing::prefix::command, framing::prefix::query, framing::prefix::byte_index_upload, framing::prefix::bulk]
      - id: body
        size: 18
        type:
          switch-on: header
          cases:
            'framing::prefix::command': command_write
            'framing::prefix::query': status_query
            'framing::prefix::byte_index_upload': upload::frame_body
            'framing::prefix::bulk': combined_query
      - id: checksum
        type: u1
  combined_query:
    seq:
      - id: command
        contents: [0x03, 0x04]
      - id: domains
        contents: [0x41, 0xa5, 0x42, 0x2c]
      - id: padding
        type: standard_queries::zero_body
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
            'command_op::multi': multi
            'command_op::part_enable': parts::enable
            'command_op::power_on_behaviour': power_on::setting
        valid:
          expr: 'opcode != command_op::part_enable or (_.as<parts::enable>.part >= 1 and _.as<parts::enable>.part <= 3)'
  multi:
    seq:
      - id: sub
        type: u1
        enum: subcommand
        valid:
          in-enum: true
      - id: sub_body
        size: 16
        type:
          switch-on: sub
          cases:
            'subcommand::whole_static': whole_colour::colour
            'subcommand::source': source_parts::command
            'subcommand::music': music_selector
            'subcommand::scene': selectors::scene_with_music
            'subcommand::diy': fade_selector
  fade_selector:
    seq:
      - id: code
        type: u2le
        valid:
          min: 1
          max: 240
      - id: padding
        type: standard_queries::zero_body
  music_selector:
    seq:
      - id: mode
        type: u1
        enum: counted_palette_music::side_mode
        valid:
          in-enum: true
      - id: sensitivity
        type: u1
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
            - standard_queries::domain::source_parts
            - standard_queries::domain::power_on_behaviour
      - id: body
        size: 17
        type:
          switch-on: domain
          cases:
            'standard_queries::domain::segments': standard_queries::segment_query_body(3)
            _: standard_queries::zero_body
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
          any-of: [framing::prefix::command, framing::prefix::query, framing::prefix::report, framing::prefix::byte_index_upload, framing::prefix::bulk]
      - id: body
        size: 18
        type:
          switch-on: header
          cases:
            'framing::prefix::query': status_reply(segment_count, segment_group_size)
            'framing::prefix::report': report
            'framing::prefix::byte_index_upload': upload_ack
            'framing::prefix::bulk': bulk_status::frame_body
            _: command_ack::ack(header.to_i)
      - id: checksum
        type: u1
  upload_ack:
    seq:
      - id: opcode
        type: u1
        valid:
          any-of: [0x41, 0x58, 0x5a]
      - id: prefix
        type: u1
        if: opcode == 0x41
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
            - standard_status::domain::power
            - standard_status::domain::brightness
            - standard_status::domain::colour_mode
            - standard_status::domain::segments
            - standard_status::domain::source_parts
            - standard_status::domain::power_on_behaviour
      - id: body
        size: 17
        type:
          switch-on: domain
          cases:
            'standard_status::domain::power': standard_status::power_body
            'standard_status::domain::brightness': standard_status::brightness_body
            'standard_status::domain::colour_mode': colour_mode
            'standard_status::domain::segments': segment_page(segment_count, segment_group_size, false)
            'standard_status::domain::source_parts': source_parts::detail
            'standard_status::domain::power_on_behaviour': power_on::reply_body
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
            'read_mode::music': music_reply
            'read_mode::scene': standard_status::scene_mode
            'read_mode::diy': standard_status::diy_mode
    instances:
      mode:
        value: 'selector == read_mode::whole ? read_mode::static : selector'
  music_reply:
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
            'lamp_reports::report::detail': source_parts::report
enums:
  subcommand:
    0x04: scene
    0x0a: diy
    0x0d: whole_static
    0x13: music
    0x2c: source
  command_op:
    0x01: power
    0x04: brightness
    0x05: multi
    0x30: part_enable
    0x41: power_on_behaviour
  read_mode:
    0x04: scene
    0x0a: diy
    0x0d: whole
    0x13: music
    0x2c: static
