meta:
  id: projector
  endian: le
  imports:
    - shared_values
enums:
  movement_direction:
    0: up
    1: down
  source_selection:
    1: unified
    2: split
  light_pattern:
    1: fade
    2: breathe
    3: blink
    4: stream
  command_op:
    0x30: projection
    0x31: playback
    0x32: volume
    0x33: disconnect_speaker
    0x04: brightness
    0x05: multi
  upload_kind:
    0x0c: appearance
    0x58: scene
types:
  appearance_query:
    seq:
      - id: header
        contents: [0xac]
      - id: body
        type: appearance_request
      - id: checksum
        type: u1
  appearance_request:
    seq:
      - id: selector
        contents: [3, 5, 12]
      - id: padding
        type: u1
        repeat: expr
        repeat-expr: 15
        valid: 0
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
  reported_appearance:
    doc: Protocol 1/1 reads signed source settings and only the complete RGB triples present.
    seq:
      - id: stars
        type: s1
      - id: star_brightness
        type: s1
      - id: star_motion
        size: 4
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
    params:
      - id: expanded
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
        type: palette(expanded and split == 1)
      - id: fine
        type: palette(true)
        if: expanded and split == 1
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
      is_on:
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
