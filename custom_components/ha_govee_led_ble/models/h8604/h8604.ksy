meta:
  id: h8604
  title: Govee H8604 BLE protocol
  endian: le
  imports:
  - ../../protocol/blocks/framing
  - ../../protocol/blocks/standard_commands
  - ../../protocol/blocks/standard_queries
  - ../../protocol/blocks/standard_status
  - ../../protocol/blocks/dreamview_module
  - ../../protocol/blocks/lamp_reports
  - ../../protocol/blocks/segment_page
  - ../../protocol/blocks/command_ack
  - ../../protocol/blocks/power_on
  - ../../protocol/blocks/video_settings
  - ../../protocol/blocks/selectors
  - ../../protocol/blocks/upload
  - ../../protocol/blocks/effect_bodies
  - ../../protocol/blocks/hdmi_video
  - ../../protocol/blocks/part_info
doc: An HDMI sync box that matches connected lighting to the colours on screen.
enums:
  command_op:
    1: power
    4: brightness
    5: multi
    96: dreamview_module
    65: power_on_behaviour
    174: relative_brightness
    169: display_setting
    163: gradual
    182: hdmi_box_light
types:
  upload_body:
    seq:
    - id: header
      type: upload::header
    - id: subtype
      type: u1
      enum: effect_bodies::upload_subtype
      valid:
        any-of:
        - effect_bodies::upload_subtype::paint_diy
        - effect_bodies::upload_subtype::palette_scene
        - effect_bodies::upload_subtype::palette_diy
        - effect_bodies::upload_subtype::graffiti_scene
        - effect_bodies::upload_subtype::layered_effect
    - id: body
      size-eos: true
      type:
        switch-on: subtype
        cases:
          effect_bodies::upload_subtype::paint_diy: effect_bodies::paint_diy
          effect_bodies::upload_subtype::palette_scene: effect_bodies::palette_scene
          effect_bodies::upload_subtype::palette_diy: effect_bodies::palette_diy
          effect_bodies::upload_subtype::graffiti_scene: effect_bodies::graffiti_scene_body
          effect_bodies::upload_subtype::layered_effect: effect_bodies::layered_effect
  write:
    seq:
    - id: header
      type: u1
      enum: framing::prefix
      valid:
        any-of:
        - framing::prefix::command
        - framing::prefix::query
        - framing::prefix::byte_index_upload
    - id: body
      size: 18
      type:
        switch-on: header
        cases:
          'framing::prefix::command': command_write
          'framing::prefix::byte_index_upload': upload::frame_body
          'framing::prefix::query': status_query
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
        any-of:
        - framing::prefix::query
        - framing::prefix::command
        - framing::prefix::report
        - framing::prefix::byte_index_upload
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
          command_op::dreamview_module: dreamview_module::command
          command_op::power: standard_commands::power_cmd
          command_op::brightness: standard_commands::brightness_cmd
          command_op::multi: multi
          command_op::power_on_behaviour: power_on::setting
          command_op::relative_brightness: video_settings::relative_brightness
          command_op::display_setting: display_setting
          command_op::gradual: standard_commands::flag_cmd
          command_op::hdmi_box_light: video_settings::hdmi_box_light
  multi:
    seq:
    - id: sub
      type: u1
      enum: standard_commands::multi_sub
      valid:
        any-of:
        - standard_commands::multi_sub::static
        - standard_commands::multi_sub::video
        - standard_commands::multi_sub::diy
        - standard_commands::multi_sub::music
        - standard_commands::multi_sub::scene
    - id: sub_body
      size: 16
      type:
        switch-on: sub
        cases:
          standard_commands::multi_sub::static: standard_commands::static_cmd
          standard_commands::multi_sub::video: hdmi_video::selector
          standard_commands::multi_sub::diy: selectors::diy_selector
          standard_commands::multi_sub::music: selectors::music_selector
          standard_commands::multi_sub::scene: selectors::scene_with_music
  status_query:
    seq:
    - id: domain
      type: u1
      enum: standard_queries::domain
      valid:
        any-of:
        - standard_queries::domain::dreamview_module
        - standard_queries::domain::power
        - standard_queries::domain::brightness
        - standard_queries::domain::colour_mode
        - standard_queries::domain::firmware
        - standard_queries::domain::hardware
        - standard_queries::domain::wifi_firmware
        - standard_queries::domain::physical_ic_count
        - standard_queries::domain::power_on_behaviour
        - standard_queries::domain::relative_brightness
        - standard_queries::domain::display_setting
        - standard_queries::domain::gradual
        - standard_queries::domain::segments
        - standard_queries::domain::wifi_hardware
    - id: body
      size: 17
      type:
        switch-on: domain
        cases:
          standard_queries::domain::dreamview_module: dreamview_module::query
          standard_queries::domain::colour_mode: standard_queries::colour_mode_query_body
          standard_queries::domain::relative_brightness: video_settings::relative_brightness_query
          standard_queries::domain::display_setting: display_setting_query
          standard_queries::domain::hardware: part_info::query
          standard_queries::domain::power_on_behaviour: power_on::query_body
          standard_queries::domain::segments: standard_queries::segment_query_body(4)
          _: standard_queries::zero_body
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
        - standard_status::domain::dreamview_module
        - standard_status::domain::power
        - standard_status::domain::brightness
        - standard_status::domain::colour_mode
        - standard_status::domain::firmware
        - standard_status::domain::hardware
        - standard_status::domain::wifi_firmware
        - standard_status::domain::physical_ic_count
        - standard_status::domain::power_on_behaviour
        - standard_status::domain::relative_brightness
        - standard_status::domain::display_setting
        - standard_status::domain::gradual
        - standard_status::domain::segments
        - standard_status::domain::wifi_hardware
    - id: body
      size: 17
      type:
        switch-on: domain
        cases:
          standard_status::domain::power: standard_status::power_body
          standard_status::domain::brightness: standard_status::brightness_body
          standard_status::domain::dreamview_module: dreamview_module::reply
          standard_status::domain::colour_mode: colour_mode
          standard_status::domain::firmware: standard_status::version_body
          standard_status::domain::relative_brightness: video_settings::relative_brightness
          standard_status::domain::display_setting: display_setting_state
          standard_status::domain::hardware: device_info
          standard_status::domain::wifi_firmware: standard_status::version_body
          standard_status::domain::physical_ic_count: standard_status::physical_ic_count_body
          standard_status::domain::power_on_behaviour: power_on::reply_body
          standard_status::domain::gradual: standard_status::flag_body
          standard_status::domain::segments: segment_page(segment_count, segment_group_size,
            false)
          standard_status::domain::wifi_hardware: standard_status::version_body
  colour_mode:
    seq:
    - id: mode
      type: u1
      enum: standard_status::colour_mode
      valid:
        any-of:
        - standard_status::colour_mode::static
        - standard_status::colour_mode::scene
        - standard_status::colour_mode::diy
        - standard_status::colour_mode::music
        - standard_status::colour_mode::video
    - id: mode_body
      size: 16
      type:
        switch-on: mode
        cases:
          standard_status::colour_mode::static: standard_status::static_mode
          standard_status::colour_mode::scene: standard_status::scene_mode
          standard_status::colour_mode::diy: standard_status::diy_mode
          standard_status::colour_mode::music: selectors::music_selector
          standard_status::colour_mode::video: video_state
  device_info:
    seq:
    - id: selector
      type: u1
      valid:
        any-of: [3, 8]
    - id: text
      type: strz
      encoding: ASCII
      if: selector == 3
    - id: prefix
      size: 2
      if: selector == 8
    - id: box_light
      type: video_settings::hdmi_box_light
      if: selector == 8
    - id: tail
      size-eos: true
  video_state:
    seq:
    - id: source
      type: u1
    - id: effect
      type: u1
      valid:
        any-of: [8, 9]
    - id: saturation
      type: u1
    - id: sound_effects
      type: u1
      valid:
        max: 1
    - id: reserved
      type: u1
    - id: softness
      type: u1
    - id: unknown_tail
      size-eos: true
  display_setting:
    seq:
    - id: setting
      type: u1
      enum: video_settings::display_setting_id
      valid:
        any-of:
        - video_settings::display_setting_id::hdmi_input
        - video_settings::display_setting_id::video_saturation
        - video_settings::display_setting_id::video_sensitivity
        - video_settings::display_setting_id::colour_calibration
        - video_settings::display_setting_id::black_border
        - video_settings::display_setting_id::hdmi_blank_screen
    - id: len
      type: u1
    - id: payload
      size: len
      type:
        switch-on: setting
        cases:
          video_settings::display_setting_id::hdmi_input: video_settings::hdmi_input
          video_settings::display_setting_id::video_saturation: video_settings::saturation
          video_settings::display_setting_id::video_sensitivity: video_settings::saturation
          video_settings::display_setting_id::colour_calibration: video_settings::colour_calibration
          video_settings::display_setting_id::black_border: video_settings::black_border
          video_settings::display_setting_id::hdmi_blank_screen: video_settings::hdmi_blank_screen
    - id: zeros
      type: u1
      valid: 0
      repeat: eos
  display_setting_query:
    seq:
    - id: setting
      type: u1
      enum: video_settings::display_setting_id
      valid:
        any-of:
        - video_settings::display_setting_id::hdmi_input
        - video_settings::display_setting_id::video_saturation
        - video_settings::display_setting_id::video_sensitivity
        - video_settings::display_setting_id::colour_calibration
        - video_settings::display_setting_id::black_border
        - video_settings::display_setting_id::hdmi_blank_screen
    - id: zeros
      type: u1
      valid: 0
      repeat: eos
  display_setting_state:
    seq:
    - id: setting
      type: u1
      enum: video_settings::display_setting_id
      valid:
        any-of:
        - video_settings::display_setting_id::hdmi_input
        - video_settings::display_setting_id::video_saturation
        - video_settings::display_setting_id::video_sensitivity
        - video_settings::display_setting_id::colour_calibration
        - video_settings::display_setting_id::black_border
        - video_settings::display_setting_id::hdmi_blank_screen
    - id: len
      type: u1
    - id: payload
      size: len
      type:
        switch-on: setting
        cases:
          video_settings::display_setting_id::hdmi_input: video_settings::hdmi_input_state
          video_settings::display_setting_id::video_saturation: video_settings::saturation
          video_settings::display_setting_id::video_sensitivity: video_settings::saturation
          video_settings::display_setting_id::colour_calibration: video_settings::colour_calibration
          video_settings::display_setting_id::black_border: video_settings::black_border
          video_settings::display_setting_id::hdmi_blank_screen: video_settings::hdmi_blank_screen
    - id: unknown_tail
      size-eos: true
