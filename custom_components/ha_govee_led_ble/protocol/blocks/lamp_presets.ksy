meta:
  id: lamp_presets
  title: Presets stored for a lamp's own button
  endian: le
  imports:
    - framing
    - shared_values
doc: |
  One ordered list that mixes colours, scenes and section colours. The final byte is the
  XOR of bytes 0 through 18. This root is the shape the shared writer builds; each SKU
  schema declares which of its messages it accepts.
seq:
  - id: header
    type: u1
    enum: framing::prefix
  - id: body
    size: 18
    type:
      switch-on: header
      cases:
        'framing::prefix::command': deletion
        'framing::prefix::bulk': preset_query
        'framing::prefix::query': page_query
  - id: checksum
    type: u1
enums:
  preset_operation:
    3: add
    4: reorder
  separate_operation:
    0x72: count
    0x73: colours
    0x74: scenes
    0x77: delete
    0x78: reorder
types:
  separate_frame:
    doc: Lamps that keep colours apart from scenes.
    seq:
      - id: header
        type: u1
        enum: framing::prefix
      - id: opcode
        type: u1
      - id: body
        size: 17
      - id: checksum
        type: u1
  separate_colours:
    doc: Every colour, in order. The lamp has no command for changing just one.
    seq:
      - id: kind
        contents: [2]
      - id: num_colours
        type: u1
      - id: colours
        size: 4
        repeat: expr
        repeat-expr: num_colours
  separate_scene:
    params:
      - id: is_music_one_byte
        type: bool
    seq:
      - id: kind
        contents: [1]
      - id: scene_code
        type: u2
      - id: music_code
        type: u2
        if: not is_music_one_byte
      - id: one_byte_music_code
        type: u1
        if: is_music_one_byte
      - id: stored
        type: stored_scene
  page_query:
    doc: Group 0 asks how many presets there are; group 1 asks for a page of them.
    seq:
      - id: domain
        contents: [0x7b]
      - id: group
        type: u1
      - id: page
        type: u1
      - id: padding
        size-eos: true
  deletion:
    seq:
      - id: opcode
        contents: [0x7c]
      - id: body
        size: 17
        type: delete_preset
  preset_query:
    seq:
      - id: command
        contents: [0x04]
      - id: padding
        size: 17
  preset_segments:
    seq:
      - id: num_groups
        type: u1
      - id: groups
        type: preset_group
        repeat: expr
        repeat-expr: num_groups
      - id: tail
        size-eos: true
  preset_group:
    seq:
      - id: kind
        type: u1
      - id: num_positions
        type: u1
      - id: rgb
        type: shared_values::rgb
        if: kind == 0
      - id: brightness
        type: u1
        if: kind != 0
      - id: positions
        type: u1
        repeat: expr
        repeat-expr: num_positions
  preset_colour:
    seq:
      - id: white
        type: u1
      - id: rgb
        type: shared_values::rgb
        if: white == 0
      - id: kelvin
        type: u2be
        if: white != 0
      - id: reserved
        type: u1
        if: white != 0
  preset_scene:
    seq:
      - id: scene_code
        type: u2
      - id: music_code
        type: u2
  preset_edit:
    seq:
      - id: operation
        type: u1
        enum: preset_operation
        valid:
          in-enum: true
      - id: num_entries
        type: u1
        if: operation == preset_operation::reorder
      - id: entries
        type: preset_entry
        repeat: expr
        repeat-expr: 'operation == preset_operation::add ? 1 : num_entries'
      - id: scene
        type: preset_scene_add
        if: operation == preset_operation::add and entries[0].kind == 1
  preset_scene_add:
    seq:
      - id: music_code
        type: u2
      - id: stored
        type: stored_scene
  stored_scene:
    doc: What the lamp plays with the scene. A scene it knows by its code alone has nothing to keep.
    seq:
      - id: subtype
        type: u1
      - id: len_data
        type: u2
        if: subtype != 0xff
      - id: data
        size: len_data
        if: subtype != 0xff
  preset_entry:
    seq:
      - id: kind
        type: u1
        valid:
          max: 2
      - id: len_segments
        type: u1
        if: kind == 2
      - id: value
        size: 'kind == 2 ? len_segments : (kind == 1 ? 2 : 4)'
  delete_preset:
    seq:
      - id: kind
        type: u1
        valid:
          max: 2
      - id: white
        type: u1
        if: kind == 0
      - id: identifier
        size: 'kind == 2 ? 1 : (kind == 0 and white == 0 ? 3 : 2)'
      - id: padding
        size-eos: true
