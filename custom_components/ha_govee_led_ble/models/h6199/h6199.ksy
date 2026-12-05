meta:
  id: h6199
  title: Govee H6199 BLE protocol
  endian: le
  imports:
    - ../../protocol/blocks/standard_commands
    - ../../protocol/blocks/standard_queries
    - ../../protocol/blocks/standard_status
    - ../../protocol/blocks/lamp_reports
    - ../../protocol/blocks/selectors
    - ../../protocol/blocks/segment_page
    - ../../protocol/blocks/colour_segment_page
    - ../../protocol/blocks/command_ack
    - ../../protocol/blocks/upload
    - ../../protocol/blocks/a1_upload
    - ../../protocol/blocks/early_commands
    - ../../protocol/blocks/video_settings
    - ../../protocol/blocks/camera_controls
    - ../../protocol/blocks/dreamview
    - ../../protocol/blocks/effect_bodies
doc: |
  Everything H6199 sends and receives. Every frame is 20 bytes and ends with the
  XOR of bytes 0 through 18. `write` is every frame we may send; outgoing frames
  that do not parse with it are refused. `notify` is every frame the device sends.
  Protocol 1/1 lamps speak the early command language: a brightness register,
  their own static colour and music selectors, DIY uploads in A1 frames and colour
  only segment pages (0xa2). The others speak the standard language and read
  brightness and colour four per page (0xa5). Brightness is one frame in both,
  so its byte is a percentage or a register and the schema cannot bound it; the
  writers do. The lamp has a camera: the video selector sets how it follows the screen,
  and the video setting commands its white balance, edge brightness and blank screen.
  DreamView is switched and its settings and members' state are read on every lamp
  whose command language is known.
  Camera controls (strip direction, camera position, gradient) and the camera's
  status are read and written on every lamp whose command language is known.
types:
  write:
    seq:
      - id: header
        type: u1
        valid:
          any-of: [0x33, 0xaa, 0xa3, 0xa1]
      - id: body
        size: 18
        type:
          switch-on: header
          cases:
            0x33: command_write
            0xaa: status_query
            0xa3: upload::frame_body
            0xa1: a1_upload::frame_body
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
          any-of: [0xaa, 0x33, 0xa3, 0xa1, 0xee]
      - id: body
        size: 18
        type:
          switch-on: header
          cases:
            0xaa: status_reply(segment_count, segment_group_size)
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
            - standard_commands::command_op::display_setting
            - standard_commands::command_op::relative_brightness
            - standard_commands::command_op::strip_direction
            - standard_commands::command_op::camera_position
            - standard_commands::command_op::gradual
            - standard_commands::command_op::dreamview
            - standard_commands::command_op::dreamview_members
            - standard_commands::command_op::dreamview_brightness
            - standard_commands::command_op::dreamview_saturation
            - standard_commands::command_op::dreamview_sample
            - standard_commands::command_op::dreamview_sound
            - standard_commands::command_op::dreamview_module
      - id: body
        size: 17
        type:
          switch-on: opcode
          cases:
            'standard_commands::command_op::power': standard_commands::power_cmd
            'standard_commands::command_op::brightness': early_commands::brightness_register
            'standard_commands::command_op::multi': multi
            'standard_commands::command_op::display_setting': video_settings::display_setting
            'standard_commands::command_op::relative_brightness': video_settings::relative_brightness
            'standard_commands::command_op::strip_direction': camera_controls::control_value
            'standard_commands::command_op::camera_position': camera_controls::control_value
            'standard_commands::command_op::gradual': camera_controls::control_value
            'standard_commands::command_op::dreamview': dreamview::flag
            'standard_commands::command_op::dreamview_members': dreamview::member_connection
            'standard_commands::command_op::dreamview_brightness': dreamview::member_level
            'standard_commands::command_op::dreamview_saturation': dreamview::flag
            'standard_commands::command_op::dreamview_sample': dreamview::sample
            'standard_commands::command_op::dreamview_sound': dreamview::sound
            'standard_commands::command_op::dreamview_module': dreamview::module_state
  multi:
    seq:
      - id: sub
        type: u1
        enum: standard_commands::multi_sub
        valid:
          any-of:
            - standard_commands::multi_sub::video
            - standard_commands::multi_sub::scene
            - standard_commands::multi_sub::diy
            - standard_commands::multi_sub::music
            - standard_commands::multi_sub::static
            - standard_commands::multi_sub::early_static_colour
            - standard_commands::multi_sub::early_music
      - id: sub_body
        size: 16
        type:
          switch-on: sub
          cases:
            'standard_commands::multi_sub::video': selectors::video_selector
            'standard_commands::multi_sub::scene': selectors::scene_activate
            'standard_commands::multi_sub::diy': selectors::diy_selector
            'standard_commands::multi_sub::music': selectors::music_selector
            'standard_commands::multi_sub::static': static
            'standard_commands::multi_sub::early_static_colour': early_commands::static_colour
            'standard_commands::multi_sub::early_music': early_commands::music_selector
  static:
    seq:
      - id: static_sub
        type: u1
        enum: standard_commands::static_sub
        valid:
          any-of:
            - standard_commands::static_sub::colour
            - standard_commands::static_sub::brightness
      - id: static_body
        size: 15
        type:
          switch-on: static_sub
          cases:
            'standard_commands::static_sub::colour': standard_commands::static_colour
            'standard_commands::static_sub::brightness': standard_commands::static_brightness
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
            - standard_queries::domain::segments
            - standard_queries::domain::colour_segments
            - standard_queries::domain::strip_direction
            - standard_queries::domain::camera_position
            - standard_queries::domain::camera_status
            - standard_queries::domain::gradual
            - standard_queries::domain::wifi_hardware
            - standard_queries::domain::wifi_firmware
            - standard_queries::domain::display_setting
            - standard_queries::domain::relative_brightness
            - standard_queries::domain::dreamview_members
            - standard_queries::domain::dreamview_brightness
            - standard_queries::domain::dreamview_saturation
            - standard_queries::domain::dreamview_sample
            - standard_queries::domain::dreamview_sound
            - standard_queries::domain::dreamview
            - standard_queries::domain::dreamview_module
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
            'standard_queries::domain::segments': standard_queries::segment_query_body(5)
            'standard_queries::domain::colour_segments': standard_queries::segment_query_body(4)
            'standard_queries::domain::strip_direction': standard_queries::zero_body
            'standard_queries::domain::camera_position': standard_queries::zero_body
            'standard_queries::domain::camera_status': standard_queries::zero_body
            'standard_queries::domain::gradual': standard_queries::zero_body
            'standard_queries::domain::wifi_hardware': standard_queries::zero_body
            'standard_queries::domain::wifi_firmware': standard_queries::zero_body
            'standard_queries::domain::display_setting': video_settings::display_setting_query
            'standard_queries::domain::relative_brightness': video_settings::relative_brightness_query
            'standard_queries::domain::dreamview_members': standard_queries::zero_body
            'standard_queries::domain::dreamview_brightness': standard_queries::zero_body
            'standard_queries::domain::dreamview_saturation': standard_queries::zero_body
            'standard_queries::domain::dreamview_sample': standard_queries::zero_body
            'standard_queries::domain::dreamview_sound': standard_queries::zero_body
            'standard_queries::domain::dreamview': standard_queries::zero_body
            'standard_queries::domain::dreamview_module': dreamview::module_query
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
            - standard_status::domain::segments
            - standard_status::domain::colour_segments
            - standard_status::domain::strip_direction
            - standard_status::domain::camera_position
            - standard_status::domain::camera_status
            - standard_status::domain::gradual
            - standard_status::domain::wifi_hardware
            - standard_status::domain::wifi_firmware
            - standard_status::domain::display_setting
            - standard_status::domain::relative_brightness
            - standard_status::domain::dreamview_members
            - standard_status::domain::dreamview_brightness
            - standard_status::domain::dreamview_saturation
            - standard_status::domain::dreamview_sample
            - standard_status::domain::dreamview_sound
            - standard_status::domain::dreamview
            - standard_status::domain::dreamview_module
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
            'standard_status::domain::segments': segment_page(segment_count, segment_group_size, false)
            'standard_status::domain::colour_segments': colour_segment_page(segment_count, segment_group_size)
            'standard_status::domain::strip_direction': camera_controls::control_value
            'standard_status::domain::camera_position': camera_controls::control_value
            'standard_status::domain::camera_status': camera_controls::camera_state
            'standard_status::domain::gradual': camera_controls::control_value
            'standard_status::domain::wifi_hardware': standard_status::version_body
            'standard_status::domain::wifi_firmware': standard_status::version_body
            'standard_status::domain::display_setting': video_settings::display_setting_state
            'standard_status::domain::relative_brightness': video_settings::relative_brightness
            'standard_status::domain::dreamview_members': dreamview::connections
            'standard_status::domain::dreamview_brightness': dreamview::levels
            'standard_status::domain::dreamview_saturation': dreamview::flag
            'standard_status::domain::dreamview_sample': dreamview::sample
            'standard_status::domain::dreamview_sound': dreamview::sound
            'standard_status::domain::dreamview': dreamview::flag
            'standard_status::domain::dreamview_module': dreamview::module_state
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
            - effect_bodies::upload_subtype::palette_diy
      - id: body
        size-eos: true
        type:
          switch-on: subtype
          cases:
            'effect_bodies::upload_subtype::palette_scene': effect_bodies::palette_scene
            'effect_bodies::upload_subtype::layered_effect': effect_bodies::layered_effect
            'effect_bodies::upload_subtype::palette_diy': effect_bodies::palette_diy
  a1_upload_body:
    doc: A reassembled A1 upload, including its zero padding to whole frames.
    seq:
      - id: unknown_slot
        doc: Sent as 0xfe before every palette DIY body; its meaning is not established.
        contents: [0xfe]
      - id: body
        size-eos: true
        type: effect_bodies::palette_diy
