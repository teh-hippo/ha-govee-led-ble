meta:
  id: dreamview_module
  title: Module-addressed DreamView settings
  endian: le
  imports:
    - framing
    - /protocol/blocks/dreamview
seq:
  - id: header
    type: u1
    enum: framing::prefix
  - id: module
    contents: [0x60]
  - id: body
    size: 17
    type:
      switch-on: header
      cases:
        'framing::prefix::command': command
        'framing::prefix::query': query
  - id: checksum
    type: u1
enums:
  selector:
    0x01: switch
    0x03: brightness
    0x04: same_brightness
    0x05: members
    0x09: saturation
    0x0a: sample
    0x0b: sound
types:
  command:
    seq:
      - id: setting
        type: u1
        enum: selector
        valid:
          in-enum: true
      - id: body
        size-eos: true
        type:
          switch-on: setting
          cases:
            'selector::switch': switch_write
            'selector::brightness': dreamview::member_level
            'selector::same_brightness': dreamview::flag
            'selector::members': dreamview::member_connection
            'selector::saturation': dreamview::flag
            'selector::sample': dreamview::sample
            'selector::sound': dreamview::sound
  reply:
    seq:
      - id: setting
        type: u1
        enum: selector
        valid:
          in-enum: true
      - id: body
        size-eos: true
        type:
          switch-on: setting
          cases:
            'selector::switch': dreamview::flag
            'selector::brightness': dreamview::levels
            'selector::same_brightness': dreamview::flag
            'selector::members': dreamview::connections
            'selector::saturation': dreamview::flag
            'selector::sample': dreamview::sample
            'selector::sound': dreamview::sound
  query:
    seq:
      - id: setting
        type: u1
        enum: selector
        valid:
          in-enum: true
      - id: group_id
        contents: [1]
        if: setting == selector::switch
      - id: zeros
        type: u1
        valid: 0
        repeat: eos
  switch_write:
    seq:
      - id: value
        type: u1
      - id: group_id
        contents: [1]
      - id: unknown_tail
        size-eos: true
