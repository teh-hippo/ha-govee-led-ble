meta:
  id: music_group
  title: Music group settings without a group identifier
  imports:
    - framing
    - dreamview_module
    - dreamview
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
types:
  command:
    seq:
      - id: setting
        type: u1
        enum: dreamview_module::selector
        valid:
          any-of: [dreamview_module::selector::switch, dreamview_module::selector::brightness, dreamview_module::selector::same_brightness]
      - id: body
        size-eos: true
        type:
          switch-on: setting
          cases:
            'dreamview_module::selector::brightness': dreamview::member_level
            _: dreamview::flag
  query:
    seq:
      - id: setting
        type: u1
        enum: dreamview_module::selector
        valid:
          any-of: [dreamview_module::selector::switch, dreamview_module::selector::brightness, dreamview_module::selector::same_brightness]
      - id: zeros
        type: u1
        valid: 0
        repeat: eos
