meta:
  id: dreamview
  title: DreamView "33" commands, their queries and replies
  endian: le
doc: |
  DreamView lets a camera lamp drive a group of member lamps it connects to itself.
  20-byte command frames; the final byte is the XOR of bytes 0 through 18. This root
  is the shape the writer builds; each SKU schema declares what it accepts. Queries
  are the standard "aa" frame with the command as its domain; replies carry the
  bodies below. Layouts come from the reference; bytes it does not read stay opaque.
seq:
  - id: header
    contents: [0x33]
  - id: command
    type: u1
    enum: command
  - id: body
    size: 17
    type:
      switch-on: command
      cases:
        'command::switch': flag
        'command::saturation': flag
        'command::sample': sample
        'command::sound': sound
        'command::member_brightness': member_level
        'command::member_connections': member_connection
        'command::module': module_state
  - id: checksum
    type: u1
enums:
  command:
    0x42: clear_members
    0x43: member_connections
    0x50: member_brightness
    0x51: saturation
    0x52: sample
    0x53: sound
    0x54: switch
    0x56: delete
    0x60: module
  module_setting:
    0x04: same_brightness
  sample_area:
    0: all
    1: part
  sample_content:
    0: game
    1: movie
  sample_content_movie_first:
    0: movie
    1: game
types:
  flag:
    doc: DreamView off (0) or on (1); also saturation as a percentage.
    seq:
      - id: value
        type: u1
      - id: unknown_tail
        size-eos: true
  sample:
    doc: Which part of the picture the members follow, and for what content.
    seq:
      - id: area
        type: u1
        enum: sample_area
      - id: content
        type: u1
        enum: sample_content
      - id: unknown_tail
        size-eos: true
  sound:
    seq:
      - id: is_on
        type: u1
      - id: softness
        type: u1
      - id: unknown_tail
        size-eos: true
  member_level:
    doc: Sets one position's brightness; position 0 is the lamp itself, or the whole group with one brightness.
    seq:
      - id: level
        type: u1
      - id: position
        type: u1
      - id: unknown_tail
        size-eos: true
  member_connection:
    doc: Connects or disconnects one member, numbered from 0 in group order.
    seq:
      - id: member
        type: u1
      - id: connected
        type: u1
      - id: unknown_tail
        size-eos: true
  levels:
    doc: Brightness by position; position 0 is the lamp itself, then each member in group order.
    seq:
      - id: level
        type: u1
        repeat: eos
  connections:
    doc: One byte per member slot, in group order; zero means not connected.
    seq:
      - id: connected
        type: u1
        repeat: expr
        repeat-expr: 10
      - id: unknown_tail
        size-eos: true
  module_query:
    seq:
      - id: setting
        type: u1
        enum: module_setting
      - id: zeros
        type: u1
        valid: 0
        repeat: eos
  module_state:
    seq:
      - id: setting
        type: u1
        enum: module_setting
      - id: body
        size-eos: true
        type:
          switch-on: setting
          cases:
            'module_setting::same_brightness': flag
