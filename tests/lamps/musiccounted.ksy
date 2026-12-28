meta:
  id: musiccounted
  title: Test-only counted-palette music protocol
  endian: le
  imports:
    - /protocol/blocks/counted_palette_music
    - /protocol/blocks/standard_commands
    - /protocol/blocks/upload
types:
  write:
    seq:
      - id: header
        type: u1
        valid:
          any-of: [0x33, 0xa3]
      - id: body
        size: 18
        type:
          switch-on: header
          cases:
            0x33: command
            0xa3: upload::frame_body
      - id: checksum
        type: u1
  command:
    seq:
      - id: opcode
        type: u1
        enum: standard_commands::command_op
        valid:
          any-of:
            - standard_commands::command_op::multi
            - standard_commands::command_op::power
      - id: body
        size: 17
        type:
          switch-on: opcode
          cases:
            'standard_commands::command_op::multi': multi
            'standard_commands::command_op::power': standard_commands::power_cmd
  multi:
    seq:
      - id: sub
        type: u1
        enum: standard_commands::multi_sub
        valid: standard_commands::multi_sub::music
      - id: selector
        size: 16
        type: music_selector
  music_selector:
    seq:
      - id: mode
        type: u1
      - id: sensitivity
        type: u1
      - id: padding
        size-eos: true
  upload_body:
    seq:
      - id: header
        type: upload::header
      - id: subtype
        type: u1
        valid: 0x41
      - id: body
        size-eos: true
        type: counted_palette_music::outdoor
