meta:
  id: h6093
  title: Govee H6093 BLE protocol
  endian: le
  -builds-messages: true
  imports:
    - ../../protocol/blocks/framing
    - ../../protocol/blocks/effect_bodies
    - ../../protocol/blocks/shared_values
    - ../../protocol/blocks/standard_queries
    - ../../protocol/blocks/upload
doc: A projector that casts stars and moving colours onto walls and ceilings.
enums:
  movement_direction:
    0: up
    1: down
  source_selection:
    1: unified
    2: split
  light_pattern:
    1: gradient
    2: breathe
    3: twinkle
    4: rainbow
  preset_operation:
    0x24: count
    0x26: scenes
    0x28: delete
    0x29: reorder
  command_op:
    0x01: power
    0x28: delete_preset
    0x29: reorder_presets
    0x30: projection
    0x31: playback
    0x32: volume
    0x33: disconnect_speaker
    0x04: brightness
    0x05: multi
  upload_kind:
    0x0b: presets
    0x0c: appearance
    0x58: scene
  report_kind:
    0x20: brightness
    0x30: projection_switches
    0x31: projector_audio
  mode:
    0x04: scene
    0x0a: diy
    0x0c: appearance
    0x0d: whole_static
  domain:
    0x01: power
    0x24: preset_count
    0x26: preset_scenes
    0x34: parts
    0x04: brightness
    0x05: colour_mode
    0x06: firmware
    0x07: hardware
types:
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
            'framing::prefix::bulk': appearance_request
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
          any-of: [framing::prefix::query, framing::prefix::command, framing::prefix::byte_index_upload, framing::prefix::report, framing::prefix::bulk]
      - id: body
        size: 18
        type:
          switch-on: header
          cases:
            'framing::prefix::query': status_reply
            'framing::prefix::report': report
            'framing::prefix::bulk': appearance_reply
            'framing::prefix::command': ack_reply(header.to_i)
            'framing::prefix::byte_index_upload': upload_ack
      - id: checksum
        type: u1
  report:
    seq:
      - id: report
        type: u1
        enum: report_kind
        valid:
          in-enum: true
      - id: body
        size-eos: true
        type:
          switch-on: report
          cases:
            'report_kind::brightness': lamp_reports_brightness_reply
            'report_kind::projection_switches': projection_change
            'report_kind::projector_audio': audio_change
  audio_change:
    seq:
      - id: selector
        type: u1
      - id: volume
        type: s1
        if: selector == 2
      - id: speaker
        type: u1
        if: selector != 2
      - id: track
        type: u1
        if: selector != 2
      - id: remainder
        size-eos: true
    instances:
      local_sound_playback:
        value: (speaker & 0x80) != 0
        if: selector != 2
      bluetooth_speaker:
        value: (speaker & 0x40) != 0
        if: selector != 2
  projection_change:
    seq:
      - id: prefix
        type: u1
      - id: overall
        type: u1
      - id: projection
        type: u1
      - id: remainder
        size-eos: true
    instances:
      is_on:
        value: (overall & 1) != 0
      projection_on:
        value: (projection & 1) != 0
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
            'command_op::power': power_cmd
            'command_op::projection': setting
            'command_op::playback': playback
            'command_op::volume': volume
            'command_op::brightness': brightness_cmd
            'command_op::multi': multi
            'command_op::disconnect_speaker': zero_body
            'command_op::delete_preset': delete_preset
            'command_op::reorder_presets': reorder_presets
  power_cmd:
    seq:
      - id: is_on
        type: u1
  brightness_cmd:
    seq:
      - id: percent
        type: u1
        valid:
          max: 100
      - id: padding
        type: u1
        valid: 0
        repeat: eos
  multi:
    seq:
      - id: sub
        type: u1
        enum: mode
        valid:
          in-enum: true
      - id: sub_body
        size: 16
        type:
          switch-on: sub
          cases:
            'mode::scene': scene_with_music
            'mode::diy': diy_selector
            'mode::appearance': appearance_selector
  appearance_selector:
    seq:
      - id: padding
        type: u1
        repeat: eos
        valid: 0
  status_query:
    seq:
      - id: domain
        type: u1
        enum: domain
        valid:
          any-of:
            - domain::power
            - domain::parts
            - domain::brightness
            - domain::colour_mode
            - domain::firmware
            - domain::hardware
            - domain::preset_count
            - domain::preset_scenes
      - id: body
        size: 17
        type:
          switch-on: domain
          cases:
            'domain::power': zero_body
            'domain::parts': zero_body
            'domain::brightness': zero_body
            'domain::colour_mode': colour_mode_query_body
            'domain::firmware': zero_body
            'domain::preset_count': zero_body
            'domain::preset_scenes': preset_page_query
            'domain::hardware': hardware_query_body
  status_reply:
    seq:
      - id: domain
        type: u1
        enum: domain
        valid:
          any-of:
            - domain::power
            - domain::parts
            - domain::brightness
            - domain::colour_mode
            - domain::firmware
            - domain::hardware
            - domain::preset_count
            - domain::preset_scenes
      - id: body
        size: 17
        type:
          switch-on: domain
          cases:
            'domain::power': power_reply
            'domain::parts': status
            'domain::brightness': brightness_reply
            'domain::colour_mode': colour_mode
            'domain::firmware': version_reply
            'domain::preset_count': preset_count_reply
            'domain::preset_scenes': preset_scenes_reply
            'domain::hardware': device_info_reply
  colour_mode:
    seq:
      - id: mode
        type: u1
        enum: mode
      - id: mode_body
        size: 16
        type:
          switch-on: mode
          cases:
            'mode::scene': scene_reply
            'mode::diy': diy_reply
            'mode::whole_static': whole_static_reply
            'mode::appearance': named_mode_reply
  power_reply:
    doc: Only the first byte is power.
    seq:
      - id: is_on
        type: u1
      - id: unknown_tail
        size-eos: true
  named_mode_reply:
    doc: What the lamp shows arrives in the combined reply.
    seq:
      - id: unknown_tail
        size-eos: true
  upload_body:
    seq:
      - id: header
        type: upload::header
      - id: subtype
        type: u1
        enum: upload_kind
        valid:
          in-enum: true
      - id: body
        size-eos: true
        type:
          switch-on: subtype
          cases:
            'upload_kind::presets': preset_edit
  preset_page_query:
    seq:
      - id: group
        type: u1
        valid:
          min: 1
      - id: padding
        size-eos: true
  preset_count_reply:
    seq:
      - id: num_scenes
        type: u1
      - id: padding
        size-eos: true
  preset_scenes_reply:
    seq:
      - id: group
        type: u1
      - id: scenes
        size: 3
        type: preset_scene
        repeat: expr
        repeat-expr: 5
      - id: padding
        size-eos: true
  preset_scene:
    seq:
      - id: scene_code
        type: u2le
      - id: music_code
        type: u1
  delete_preset:
    seq:
      - id: scene_code
        type: u2le
      - id: padding
        size-eos: true
  reorder_presets:
    seq:
      - id: num_scene_codes
        type: u1
      - id: scene_codes
        type: u2le
        repeat: expr
        repeat-expr: num_scene_codes
      - id: padding
        size-eos: true
  preset_edit:
    seq:
      - id: kind
        type: u1
        valid:
          any-of: [1]
      - id: scene
        type: preset_scene_add
        if: kind == 1
  preset_scene_add:
    seq:
      - id: scene
        type: preset_scene
      - id: subtype
        type: u1
        valid:
          any-of: [5, 0xff]
      - id: len_data
        type: u2le
        if: subtype != 0xff
      - id: data
        size: len_data
        if: subtype != 0xff
  setting:
    seq:
      - id: selector
        type: u1
        valid:
          any-of: [1, 2, 3, 4, 6, 7]
      - id: enabled
        type: u1
        valid:
          max: 1
      - id: padding
        type: u1
        repeat: expr
        repeat-expr: 15
        valid: 0
  playback:
    seq:
      - id: playing
        type: u1
        valid:
          max: 1
      - id: track
        type: u1
        valid:
          min: 1
          max: 254
      - id: padding
        type: u1
        repeat: expr
        repeat-expr: 15
        valid: 0
  volume:
    seq:
      - id: level
        type: u1
        valid:
          max: 100
      - id: padding
        type: u1
        repeat: expr
        repeat-expr: 16
        valid: 0
  scene_with_music:
    seq:
      - id: code
        type: u2le
      - id: music_code
        doc: Zero when scene audio is disabled.
        type: u2le
      - id: unknown_tail
        size-eos: true
  diy_selector:
    seq:
      - id: code
        type: u2le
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
        enum: standard_queries::colour_request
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
  appearance_request:
    seq:
      - id: selector
        contents: [3, 5, 12]
      - id: padding
        type: u1
        repeat: expr
        repeat-expr: 15
        valid: 0
  upload_ack:
    seq:
      - id: opcode
        type: u1
        enum: upload_kind
        valid:
          in-enum: true
      - id: appearance_prefix
        type: u1
        if: opcode == upload_kind::appearance
      - id: status
        type: u1
      - id: tail
        size-eos: true
    instances:
      is_success:
        value: status == 0
      template_success:
        value: tail[0] == 0
        if: opcode == upload_kind::scene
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
  whole_static_reply:
    seq:
      - id: rgb
        type: shared_values::rgb
      - id: kelvin
        type: u2be
      - id: companion
        type: shared_values::rgb
      - id: unknown_tail
        size-eos: true
  version_reply:
    seq:
      - id: text_bytes
        size-eos: true
  device_info_reply:
    doc: Selector 0x02 carries an 8-byte serial; selector 0x03 carries the ASCII hardware version.
    seq:
      - id: selector
        type: u1
        valid:
          any-of: [0x02, 0x03]
      - id: serial
        size: 8
        if: selector == 0x02
      - id: text_bytes
        if: selector == 0x03
        size-eos: true
      - id: unknown_tail
        size-eos: true
  lamp_reports_brightness_reply:
    seq:
      - id: value
        doc: As the model's brightness reply carries it.
        type: u1
      - id: unknown_tail
        size-eos: true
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
  appearance_query:
    seq:
      - id: header
        contents: [0xac]
      - id: body
        type: appearance_request
      - id: checksum
        type: u1
  appearance_reply:
    seq:
      - id: index
        type: u1
      - id: body
        size: 17
        type:
          switch-on: index
          cases:
            0: appearance_start
  appearance_start:
    seq:
      - id: frame_count
        type: u2
      - id: final_size
        type: u1
      - id: selector
        contents: [3, 5]
      - id: payload
        size: 12
  scene:
    instances:
      header_size:
        value: sizeof<u1> * 2
    seq:
      - id: marker
        contents: [0x48]
      - id: num_layers
        type: u1
      - id: layers
        type: record
        repeat: expr
        repeat-expr: num_layers
  record:
    instances:
      header_size:
        value: sizeof<u2>
    seq:
      - id: len_body
        type: u2
      - id: body
        type: layer
        size: len_body
  layer:
    instances:
      encoded_size:
        value: '9 * sizeof<u1> + sizeof<u2> + coarse.encoded_size + (control == source_selection::split ? fine.encoded_size : 0) + tail.size'
    seq:
      - id: movement
        type: u1
      - id: direction
        type: u1
        enum: movement_direction
      - id: control
        type: u1
        enum: source_selection
        valid:
          in-enum: true
      - id: coarse
        type: source
      - id: fine
        type: source
        if: control == source_selection::split
      - id: stars
        type: u1
      - id: brightness
        type: u1
      - id: flicker
        type: u1
      - id: flicker_speed
        type: u1
      - id: moving
        type: u1
      - id: movement_speed
        type: u1
      - id: duration
        type: u2
      - id: tail
        size-eos: true
  source:
    instances:
      encoded_size:
        value: 5 * sizeof<u1> + colours.num_colours * sizeof<shared_values::rgb>
    seq:
      - id: enabled
        type: u1
      - id: brightness
        type: u1
      - id: pattern
        type: u1
        enum: light_pattern
      - id: speed
        type: u1
      - id: colours
        type: palette(false)
  reported_appearance:
    doc: Protocol 1/1 reads signed source settings and only the complete RGB triples present.
    seq:
      - id: stars
        type: s1
      - id: star_brightness
        type: s1
      - id: flicker
        type: s1
      - id: flicker_speed
        type: s1
      - id: movement
        type: s1
      - id: movement_speed
        type: s1
      - id: aurora
        type: s1
      - id: aurora_speed
        type: s1
      - id: brightness
        type: s1
      - id: pattern
        type: s1
      - id: effect_speed
        type: s1
      - id: num_colours
        type: s1
      - id: colours
        type: shared_values::rgb
        repeat: expr
        repeat-expr: 'num_colours <= 0 ? 0 : [num_colours, (_io.size - _io.pos) / sizeof<shared_values::rgb>].min'
      - id: opaque_tail
        size-eos: true
  appearance:
    doc: |
      The lamp is sent the unified colours or the two channels. A kept body is Home Assistant's copy for lamps that
      report neither, and holds both.
    params:
      - id: expanded
        type: bool
      - id: kept
        type: bool
    seq:
      - id: stars
        type: u1
        valid:
          max: 1
      - id: star_brightness
        type: u1
      - id: flicker
        type: u1
        valid:
          max: 1
      - id: flicker_speed
        type: u1
      - id: movement
        type: u1
        valid:
          max: 1
      - id: movement_speed
        type: u1
      - id: aurora
        type: u1
        valid:
          max: 1
      - id: aurora_speed
        type: u1
        valid:
          max: 100
      - id: brightness
        type: u1
        valid:
          max: 100
      - id: pattern
        type: u1
        valid:
          max: 4
      - id: effect_speed
        type: u1
        valid:
          max: 100
      - id: split
        type: u1
        valid:
          max: 1
        if: expanded
      - id: coarse
        type: palette(true)
        if: expanded and (kept or split == 1)
      - id: fine
        type: palette(true)
        if: expanded and (kept or split == 1)
      - id: unified
        type: palette(false)
        if: not expanded or kept or split == 0
      - id: opaque_tail
        size-eos: true
  palette:
    params:
      - id: independent
        type: bool
    seq:
      - id: enabled
        type: u1
        if: independent
      - id: num_colours
        type: u1
      - id: colours
        type: shared_values::rgb
        repeat: expr
        repeat-expr: num_colours
  status:
    seq:
      - id: flags
        type: u1
      - id: brightness
        type: u1
      - id: speaker
        type: u1
      - id: track
        type: u1
      - id: volume
        type: u1
      - id: remainder
        size-eos: true
    instances:
      projection_on:
        value: (flags & 0x40) != 0
      projector_pairing:
        value: (flags & 0x10) != 0
      pairing_prompt:
        value: (flags & 8) != 0
      quiet_start:
        value: (flags & 0x20) != 0
      local_sound_enabled:
        value: (flags & 4) != 0
      dreamview_laser:
        value: (flags & 2) != 0
      local_sound_playback:
        value: (speaker & 0x80) != 0
      bluetooth_speaker:
        value: (speaker & 0x40) != 0
  command:
    seq:
      - id: header
        contents: [0x33]
      - id: opcode
        type: u1
        enum: command_op
      - id: body
        type:
          switch-on: opcode
          cases:
            'command_op::projection': setting
            'command_op::playback': playback
            'command_op::volume': volume
            'command_op::multi': activation
            'command_op::disconnect_speaker': empty
      - id: checksum
        type: u1
  empty:
    seq:
      - id: padding
        type: u1
        repeat: expr
        repeat-expr: 17
        valid: 0
  activation:
    seq:
      - id: subtype
        type: u1
        enum: upload_kind
        valid: upload_kind::appearance
      - id: padding
        type: u1
        repeat: expr
        repeat-expr: 16
        valid: 0
