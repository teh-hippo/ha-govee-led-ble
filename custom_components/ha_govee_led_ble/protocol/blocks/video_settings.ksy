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
  - id: checksum
    type: u1
enums:
  command_op:
    0xa9: display_setting
    0xae: relative_brightness
  display_setting_id:
    0x00: white_balance
    0x0a: blank_screen
  blank_screen_detection:
    0x01: low_brightness
    0x02: same_tone
types:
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
            'display_setting_id::white_balance': white_balance
            'display_setting_id::blank_screen': blank_screen
      - id: unknown_tail
        size-eos: true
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
        size: len
        type:
          switch-on: setting
          cases:
            'display_setting_id::white_balance': white_balance_state
            'display_setting_id::blank_screen': blank_screen
      - id: unknown_tail
        size-eos: true
  white_balance_state:
    doc: The gains a reset restores, then the gains in use.
    seq:
      - id: reset
        type: white_balance
      - id: current
        type: white_balance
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
  relative_brightness_state:
    doc: >
      Edge brightness as the lamp reports it. A lamp without the setting answers with
      zeros: selector 0 and no edges.
    seq:
      - id: selector
        type: u1
        valid:
          max: 1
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
