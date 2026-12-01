meta:
  id: h1ab2_command_write
  title: Govee H1AB2 "33" command-write envelope
  endian: le
  bit-endian: le
  imports:
    - ../govee_shared
    - ../govee_common
    - h6127_wire_write
doc: |
  SPECULATIVE: exact-SKU H1AB2 ordinary command envelope. The wire layout is
  byte-identical to the H617A command envelope, but command selection belongs
  to the H1AB2 profile. The owner read the gradual A3 register as 00 and still
  observed a fade on the next colour change; before-Gradual behaviour was not
  tested, so the visible meaning remains unqualified. Captures and ACK/readback
  establish the bytes, not that physical rendering follows the register.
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
        'command_op::power': power_cmd
        'command_op::brightness': brightness_cmd
        'command_op::multi': multi_cmd
        'command_op::multi_effect': multi_effect_cmd
        'command_op::limit': multi_effect_cmd
  - id: checksum
    type: u1
enums:
  command_op:
    0x01: power
    0x04: brightness
    0x05: multi
    0x0e: limit
    0xa3: multi_effect
  multi_sub:
    0x04: scene
    0x07: inline_diy
    0x0a: diy
    0x13: music
    0x15: static
instances:
  is_static:
    doc: Recognised static operations only, for restricted profile authorisation.
    value: >-
      opcode == command_op::multi and body.as<multi_cmd>.sub == multi_sub::static and
      (body.as<multi_cmd>.sub_body.as<static_cmd>.static_sub == 1 or
      body.as<multi_cmd>.sub_body.as<static_cmd>.static_sub == 2 or
      body.as<multi_cmd>.sub_body.as<static_cmd>.static_sub == 3)
types:
  upload_frame:
    doc: A3 transport frame used to validate the completed upload before arming its ACK.
    seq:
      - id: header
        contents: [0xa3]
      - id: index
        type: u1
      - id: body
        size: 17
        type:
          switch-on: index
          cases:
            0: upload_start
      - id: checksum
        type: u1
    instances:
      is_final:
        value: index == 0xff
  upload_start:
    seq:
      - id: header
        type: govee_common::a3_header
      - id: subtype
        type: u1
      - id: content
        size-eos: true
  multi_effect_cmd:
    doc: >
      The owner-tested A3 gradual-change register. H1AB2 returned 00 after
      disabling it and still faded on a colour change; visible semantics remain
      unqualified until baseline behaviour without enabling it is observed.
    seq:
      - id: flag
        type: u1
      - id: padding
        type: u1
        valid: 0
        repeat: eos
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
  multi_cmd:
    seq:
      - id: sub
        type: u1
        enum: multi_sub
      - id: sub_body
        size: 16
        type:
          switch-on: sub
          cases:
            'multi_sub::scene': scene_activate
            'multi_sub::inline_diy': h6127_wire_write::inline_diy
            'multi_sub::diy': govee_common::diy_selector
            'multi_sub::music': govee_common::music_selector
            'multi_sub::static': static_cmd(false)
  scene_activate:
    seq:
      - id: code
        type: u2le
      - id: scene_type
        type: u1
  segment_mask:
    seq:
      - id: bits
        type: u2le
  extended_segment_mask:
    doc: Three-byte least-significant-bit-first selection for qualified extended layouts.
    seq:
      - id: bits
        type: b24
  static_cmd:
    params:
      - id: extended
        type: bool
    seq:
      - id: static_sub
        type: u1
      - id: static_body
        size: 15
        type:
          switch-on: static_sub
          cases:
            0x01: static_color(extended)
            0x02: static_brightness(extended)
            0x03: static_brightness_all
  static_color:
    params:
      - id: extended
        type: bool
    seq:
      - id: rgb_direct
        type: govee_shared::rgb
      - id: kelvin
        type: u2be
      - id: rgb_preview
        type: govee_shared::rgb
      - id: mask
        type:
          switch-on: extended
          cases:
            false: segment_mask
            true: extended_segment_mask
      - id: unknown_tail
        size-eos: true
    instances:
      tail_size:
        value: 'extended ? 4 : 5'
  static_brightness:
    params:
      - id: extended
        type: bool
    seq:
      - id: percent
        type: u1
        valid:
          max: 100
      - id: mask
        type:
          switch-on: extended
          cases:
            false: segment_mask
            true: extended_segment_mask
      - id: unknown_tail
        size-eos: true
    instances:
      tail_size:
        value: 'extended ? 11 : 12'
  static_brightness_all:
    seq:
      - id: segment_percent
        type: u1
        valid:
          max: 100
        repeat: eos
