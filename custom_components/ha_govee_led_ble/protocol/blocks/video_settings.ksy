meta:
  id: video_settings
  title: Video setting "33" commands
  endian: le
doc: |
  20-byte command frames that set how a camera lamp renders the screen, beside the
  video mode selector, and the bodies of the queries and replies that read them. The
  final byte is the XOR of bytes 0 through 18. This root is the shape the writer
  builds; each SKU schema declares what it accepts.
seq:
  - id: header
    contents: [0x33]
  - id: opcode
    type: u1
    enum: command_op
  - id: body
    size: 17
    type:
      switch-on: opcode
      cases:
        'command_op::display_setting': display_setting
        'command_op::relative_brightness': relative_brightness
        'command_op::hdmi_box_light': hdmi_box_light
  - id: checksum
    type: u1
enums:
  command_op:
    0xa9: display_setting
    0xae: relative_brightness
    0xb6: hdmi_box_light
  display_setting_id:
    0x01: video_sensitivity
    0x03: hdmi_input
    0x05: colour_calibration
    0x0c: hdmi_blank_screen
    0x0e: video_saturation
    0x00: white_balance
    0x02: whole_relative_brightness
    0x06: white_balance_position
    0x0a: blank_screen
    0x0b: black_border
    0x11: hdr_contrast
    0x12: calibrate_white_balance
    0x13: white_balance_calibrated
  blank_screen_detection:
    0x01: low_brightness
    0x02: same_tone
  hdr_position_limit:
    1: minimum
    4: maximum
  white_balance_position_limit:
    1: minimum
    100: maximum
types:
  hdmi_box_light:
    seq:
      - id: enabled
        type: u1
        valid:
          max: 1
      - id: brightness
        type: u1
        valid:
          min: 1
          max: 100
      - id: manual
        type: u1
        valid:
          max: 1
      - id: selection
        type: u1
        valid:
          min: manual
          max: 10
      - id: tail
        size-eos: true
  display_setting:
    seq:
      - id: setting
        type: u1
        enum: display_setting_id
      - id: len
        type: u1
      - id: payload
        size: len
        type:
          switch-on: setting
          cases:
            'display_setting_id::video_saturation': saturation
            'display_setting_id::video_sensitivity': saturation
            'display_setting_id::hdmi_input': hdmi_input
            'display_setting_id::colour_calibration': colour_calibration
            'display_setting_id::hdmi_blank_screen': hdmi_blank_screen
            'display_setting_id::white_balance': white_balance
            'display_setting_id::whole_relative_brightness': whole_relative_brightness
            'display_setting_id::white_balance_position': white_balance_position
            'display_setting_id::blank_screen': blank_screen
            'display_setting_id::hdr_contrast': hdr_contrast
            'display_setting_id::black_border': black_border
      - id: unknown_tail
        size-eos: true
  whole_relative_brightness:
    seq:
      - id: level
        type: u1
        valid:
          min: 1
          max: 100
  hdmi_input:
    seq:
      - id: port
        type: u1
        valid:
          min: 1
          max: 4
  hdmi_input_state:
    seq:
      - id: port
        type: u1
      - id: reserved
        type: b4
      - id: connected
        type: b4
  hdmi_blank_screen:
    seq:
      - id: is_on
        type: u1
        valid:
          max: 1
      - id: seconds
        type: u2
  colour_calibration:
    seq:
      - id: levels
        type: u1
        repeat: eos
        valid:
          max: 100
  saturation:
    seq:
      - id: level
        type: u1
        valid:
          max: 100
  white_balance:
    doc: >
      A position on the lamp's white-balance scale, sent as its red and blue gains. Not manual (0)
      leaves the gains to the lamp.
    seq:
      - id: manual
        type: u1
        valid:
          max: 1
      - id: red
        type: u1
      - id: blue
        type: u1
  display_setting_query:
    doc: Reads one display setting.
    seq:
      - id: setting
        type: u1
        enum: display_setting_id
      - id: zeros
        type: u1
        valid: 0
        repeat: eos
  display_setting_state:
    doc: A display setting as the lamp reports it.
    seq:
      - id: setting
        type: u1
        enum: display_setting_id
      - id: len
        type: u1
      - id: payload
        size: 'setting == display_setting_id::hdr_contrast ? 2 : setting == display_setting_id::white_balance_calibrated or setting == display_setting_id::black_border or setting == display_setting_id::white_balance_position ? 1 : len'
        type:
          switch-on: setting
          cases:
            'display_setting_id::white_balance_calibrated': calibration_state
            'display_setting_id::video_saturation': saturation
            'display_setting_id::video_sensitivity': saturation
            'display_setting_id::hdmi_input': hdmi_input_state
            'display_setting_id::colour_calibration': colour_calibration
            'display_setting_id::hdmi_blank_screen': hdmi_blank_screen
            'display_setting_id::white_balance': white_balance_state
            'display_setting_id::whole_relative_brightness': whole_relative_brightness
            'display_setting_id::white_balance_position': white_balance_position_state
            'display_setting_id::blank_screen': blank_screen
            'display_setting_id::hdr_contrast': hdr_contrast_state
            'display_setting_id::black_border': black_border
      - id: unknown_tail
        size-eos: true
  calibration_state:
    seq:
      - id: calibrated
        type: u1
        valid:
          max: 1
  white_balance_state:
    doc: The gains a reset restores, then the gains in use.
    seq:
      - id: reset
        type: white_balance
      - id: current
        type: white_balance
  white_balance_position:
    doc: A directly reported position, independent of manual red and blue gains.
    seq:
      - id: position
        type: u1
        valid:
          min: white_balance_position_limit::minimum.to_i
          max: white_balance_position_limit::maximum.to_i
  white_balance_position_state:
    doc: The raw position; a value outside the writable scale stays unknown.
    seq:
      - id: position
        type: u1
  hdr_contrast:
    seq:
      - id: enabled
        type: u1
        valid: 1
      - id: position
        type: u1
        valid:
          min: hdr_position_limit::minimum.to_i
          max: hdr_position_limit::maximum.to_i
  hdr_contrast_state:
    seq:
      - id: enabled
        type: u1
        valid:
          max: 1
      - id: position
        type: u1
  black_border:
    doc: >
      Whether picture borders are ignored. The reply's preceding length byte is not
      used to locate this value; an invalid boolean cannot confirm a setting.
    seq:
      - id: is_on
        type: u1
        valid:
          max: 1
  blank_screen:
    doc: Whether a blank screen turns the strip off, how blank is detected, and each detection's delay.
    seq:
      - id: is_on
        type: u1
        valid:
          max: 1
      - id: detection
        type: u1
        enum: blank_screen_detection
      - id: low_brightness_seconds
        type: u2
      - id: same_tone_seconds
        type: u2
  relative_brightness:
    doc: Brightness of each screen edge, as a percentage of the strip's.
    seq:
      - id: selector
        contents: [0x01]
      - id: num_edges
        type: u1
      - id: edges
        type: u1
        repeat: expr
        repeat-expr: num_edges
        valid:
          max: 100
      - id: unknown_tail
        size-eos: true
  relative_brightness_query:
    seq:
      - id: selector
        contents: [0x01]
      - id: zeros
        type: u1
        valid: 0
        repeat: eos
