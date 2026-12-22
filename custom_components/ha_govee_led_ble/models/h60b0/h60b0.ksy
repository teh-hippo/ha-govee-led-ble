meta:
  id: h60b0
  title: Govee H60B0 BLE protocol
  imports:
    - ../../protocol/blocks/framing
    - ../../protocol/blocks/shared_values
    - ../../protocol/blocks/bulk_status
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
            'bulk_status::domain::power': bulk_status_power_reply
            'bulk_status::domain::brightness': bulk_status_brightness_reply
            'bulk_status::domain::colour_mode': colour_mode
            'bulk_status::domain::device_info': device_info_reply
            'bulk_status::domain::power_on_behaviour': power_on_reply
            'bulk_status::domain::segments': segment_page_reply(segment_count, group_size)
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
            'framing::prefix::bulk': bulk_status_frame_reply
            _: ack_reply(header.to_i)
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
            'standard_status::domain::power': power_reply
            'standard_status::domain::brightness': brightness_reply
            'standard_status::domain::colour_mode': colour_mode
            'standard_status::domain::segments': segment_page_reply(segment_count, segment_group_size)
            'standard_status::domain::source_parts': source_parts::detail
            'standard_status::domain::power_on_behaviour': power_on_reply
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
            'read_mode::scene': scene_reply
            'read_mode::diy': diy_reply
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
            'lamp_reports::report::brightness': lamp_reports_brightness_reply
            'lamp_reports::report::detail': source_parts::report
  power_reply:
    doc: Only the first byte is power.
    seq:
      - id: is_on
        type: u1
      - id: unknown_tail
        size-eos: true
  brightness_reply:
    doc: Only the first byte is the level.
    seq:
      - id: percent
        type: u1
      - id: unknown_tail
        size-eos: true
  scene_reply:
    seq:
      - id: scene_id
        type: u2le
      - id: unknown_tail
        size-eos: true
  diy_reply:
    doc: The reference reads a signed number. Keep its unsigned wire identity for comparison with outgoing selectors.
    seq:
      - id: signed_code
        type: s2le
      - id: unknown_tail
        size-eos: true
    instances:
      code:
        value: signed_code & 0xffff
  segment_page_reply:
    doc: |
      Brightness and colour by segment. A page can have more slots than segments;
      the unused bytes are kept but never read as segments.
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
        type: segment_record_reply
        repeat: expr
        repeat-expr: num_segments
      - id: unused
        doc: Bytes of the slots without a segment, zero or not.
        type: u1
        repeat: expr
        repeat-expr: (4 - num_segments) * 4
    instances:
      num_segments:
        doc: Meaningful record count, independent of unused wire slots and record values.
        value: 'group * group_size <= segment_count ? group_size : segment_count - (group - 1) * group_size'
  segment_record_reply:
    seq:
      - id: brightness
        type: u1
      - id: colour
        type: shared_values::rgb
  power_on_reply:
    seq:
      - id: unknown_prefix
        type: u1
      - id: state
        type: u1
        enum: power_on::power_on_state
      - id: unknown_tail
        size-eos: true
  lamp_reports_brightness_reply:
    seq:
      - id: value
        doc: As the model's brightness reply carries it.
        type: u1
      - id: unknown_tail
        size-eos: true
  bulk_status_frame_reply:
    seq:
      - id: index
        type: u1
      - id: body
        size: 17
        type:
          switch-on: index
          cases:
            0: first_frame_reply
  first_frame_reply:
    meta:
      endian: le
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
  ack_reply:
    params:
      - id: protocol
        type: u1
    seq:
      - id: opcode
        type: u1
      - id: unknown_upload_prefix
        type: u1
        if: is_upload and (opcode == effect_bodies::upload_subtype::music_body.to_i or opcode == effect_bodies::upload_subtype::native_layers.to_i)
      - id: status
        type: u1
      - id: unknown_tail
        size-eos: true
    instances:
      is_upload:
        value: protocol == framing::prefix::byte_index_upload.to_i
      is_success:
        value: status == 0
      template_status:
        doc: Absolute byte 3 when byte 2 is a template upload prefix.
        value: unknown_tail[0]
        if: is_upload and opcode == effect_bodies::upload_subtype::layered_effect.to_i
      template_success:
        value: template_status == 0
        if: is_upload and opcode == effect_bodies::upload_subtype::layered_effect.to_i
  bulk_status_power_reply:
    seq:
      - id: is_on
        type: u1
      - id: unknown_tail
        size-eos: true
  bulk_status_brightness_reply:
    seq:
      - id: percent
        type: u1
      - id: unknown_tail
        size-eos: true
  device_info_reply:
    seq:
      - id: selector
        type: u1
        enum: bulk_status::device_info_kind
      - id: detail
        size-eos: true
        type:
          switch-on: selector
          cases:
            'bulk_status::device_info_kind::ble': ble_info_reply
            'bulk_status::device_info_kind::wifi': wifi_info_reply
  ble_info_reply:
    meta:
      endian: le
    seq:
      - id: device_id
        size: 8
      - id: firmware
        type: version_triplet_reply
      - id: hardware
        type: version_triplet_reply
      - id: dsp
        type: u2
  version_triplet_reply:
    seq:
      - id: major
        type: s1
      - id: minor
        type: s1
      - id: patch
        type: s1
  wifi_info_reply:
    seq:
      - id: mac
        size: 6
      - id: firmware
        type: version_triplet_reply
      - id: hardware
        type: version_triplet_reply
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
