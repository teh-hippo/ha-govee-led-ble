meta:
  id: selectors
  title: Scene, DIY, music and video selector bodies
  endian: le
  imports:
    - shared_values
doc: |
  Mode selectors carried inside a command frame. Importing this block grants
  nothing; each SKU schema decides which selectors its command frame accepts.
types:
  scene_activate:
    seq:
      - id: code
        type: u2le
      - id: scene_type
        type: u1
  scene_with_music:
    seq:
      - id: code
        type: u2le
      - id: music_code
        doc: Zero when scene audio is disabled.
        type: u2le
      - id: unknown_tail
        size-eos: true
  diy_selector:
    seq:
      - id: code
        type: u2le
  video_selector:
    doc: >
      The lamp follows the picture its camera sees. The same body is read back while the
      mode runs; the uninterpreted suffix stays opaque.
    seq:
      - id: whole_screen
        type: u1
        valid:
          max: 1
      - id: source
        type: u1
        enum: video_source
      - id: saturation
        type: u1
        valid:
          max: 100
      - id: sound_effects
        type: u1
        valid:
          max: 1
      - id: softness
        type: u1
        valid:
          max: 100
      - id: brightness
        doc: A brightness for the whole strip in video mode; lamps that do not offer it keep what they report.
        type: u1
        valid:
          max: 100
      - id: unknown_tail
        size-eos: true
  inline_zone_video_selector:
    doc: Video mode with a three-value submode and four inline zone levels.
    seq:
      - id: submode
        type: u1
        valid:
          max: 2
      - id: source
        type: u1
        enum: video_source
        valid:
          any-of: [video_source::movie, video_source::game]
      - id: saturation
        type: u1
        valid:
          min: 1
          max: 100
      - id: sound_effects
        type: u1
        valid:
          max: 1
      - id: softness
        type: u1
        valid:
          max: 99
      - id: reserved
        contents: [0]
      - id: zones
        type: u1
        valid:
          max: 100
        repeat: expr
        repeat-expr: 4
      - id: padding
        contents: [0, 0, 0, 0, 0, 0]
  picture_capture_video_selector:
    doc: Picture then capture region, with an uninterpreted fixed byte before softness; no brightness field.
    seq:
      - id: source
        type: u1
        enum: video_source
        valid:
          any-of: [video_source::movie, video_source::game]
      - id: capture_region
        type: u1
        enum: capture_region
        valid:
          in-enum: true
      - id: saturation
        type: u1
        valid:
          min: 1
          max: 100
      - id: sound_effects
        type: u1
        valid:
          max: 1
      - id: unknown_fixed
        contents: [2]
      - id: softness
        type: u1
        valid:
          min: 1
          max: 100
      - id: unknown_tail
        size-eos: true
  four_style_video_selector:
    seq:
      - id: source
        type: u1
        enum: video_source
        valid:
          any-of: [video_source::movie, video_source::game]
      - id: picture_style
        type: u1
        valid:
          min: 8
          max: 11
      - id: saturation
        type: u1
        valid:
          min: 1
          max: 100
      - id: sound_effects
        type: u1
        valid:
          max: 1
      - id: unknown_fixed
        contents: [2]
      - id: softness
        type: u1
        valid:
          min: 1
          max: 100
      - id: unknown_tail
        size-eos: true
  picture_capture_video_state:
    doc: Signed reported parameters stay raw; the fixed byte is not interpreted or validated.
    seq:
      - id: source
        type: s1
      - id: capture_region
        type: s1
      - id: saturation
        type: s1
      - id: sound_effects
        type: s1
      - id: unknown_fixed
        type: u1
      - id: softness
        type: s1
      - id: unknown_tail
        size-eos: true
  music_selector:
    doc: >
      Modes whose parameters travel in an uploaded companion body carry only mode and
      sensitivity; the others carry their style inline. The fixed colour is a zero/nonzero flag, not a palette count.
      The uninterpreted suffix stays opaque.
    seq:
      - id: mode_id
        type: u1
        enum: music_mode
      - id: sensitivity
        type: u1
      - id: style
        type: u1
        if: has_inline_style
      - id: has_fixed_colour
        type: u1
        if: has_inline_style
      - id: rgb
        type: shared_values::rgb
        if: has_inline_style and has_fixed_colour != 0
    instances:
      has_inline_style:
        value: >-
          mode_id == music_mode::rhythm or mode_id == music_mode::spectrum or
          mode_id == music_mode::energetic or mode_id == music_mode::rolling or
          mode_id == music_mode::dynamic or mode_id == music_mode::soft
  rhythm_flag_music_selector:
    doc: >
      Music selector carried under sub-command 0x0f. Inline modes carry their
      fixed-colour flag and optional RGB inline (rhythm also carries a leading
      dynamic flag: 1 dynamic, 0 calm); companion-backed modes carry only mode
      and sensitivity.
    seq:
      - id: mode_id
        type: u1
        enum: rhythm_flag_music_mode
      - id: sensitivity
        type: u1
        valid:
          max: 99
      - id: dynamic
        type: u1
        valid:
          max: 1
        if: mode_id == rhythm_flag_music_mode::rhythm
      - id: has_fixed_colour
        type: u1
        valid:
          max: 1
        if: has_inline_colour
      - id: rgb
        type: shared_values::rgb
        if: has_inline_colour and has_fixed_colour != 0
    instances:
      has_inline_colour:
        value: >-
          mode_id == rhythm_flag_music_mode::energetic or mode_id == rhythm_flag_music_mode::hopping or
          mode_id == rhythm_flag_music_mode::rhythm or mode_id == rhythm_flag_music_mode::beat or
          mode_id == rhythm_flag_music_mode::spray or mode_id == rhythm_flag_music_mode::bounce
  rhythm_flag_music_reply:
    doc: Reply sensitivity is unrestricted and any nonzero colour flag selects RGB.
    seq:
      - id: mode_id
        type: u1
        enum: rhythm_flag_music_mode
      - id: sensitivity
        type: u1
      - id: dynamic
        type: u1
        if: mode_id == rhythm_flag_music_mode::rhythm
      - id: has_fixed_colour
        type: u1
        if: has_inline_colour
      - id: rgb
        type: shared_values::rgb
        if: has_inline_colour and has_fixed_colour != 0
      - id: unknown_tail
        size-eos: true
    instances:
      has_inline_colour:
        value: >-
          mode_id == rhythm_flag_music_mode::energetic or mode_id == rhythm_flag_music_mode::hopping or
          mode_id == rhythm_flag_music_mode::rhythm or mode_id == rhythm_flag_music_mode::beat or
          mode_id == rhythm_flag_music_mode::spray or mode_id == rhythm_flag_music_mode::bounce
enums:
  capture_region:
    0x08: part
    0x09: all
  video_source:
    0x00: movie
    0x01: game
  music_mode:
    0x00: dynamic
    0x01: soft
    0x05: energetic
    0x03: rhythm
    0x04: spectrum
    0x06: rolling
    0x07: piano_keys_alternate
    0x08: impact
    0x09: spray
    0x30: bloom
    0x31: shiny
    0x32: separation
    0x33: hopping
    0x34: piano_keys
    0x35: fountain
    0x37: day_and_night
    0x7c: sprawl
    0x7d: graffiti
    0x4d: skittles
    0x4e: candy_crush
    0x4f: fusion
    0x49: beat_palette
    0x50: torch
    0x51: shiny_palette
    0x52: glitter_palette
    0x84: palette_84
    0x85: palette_85
    0x92: palette_92
    0xa3: byte_indexed_palette
  rhythm_flag_music_mode:
    0x00: energetic
    0x02: hopping
    0x04: rhythm
    0x06: beat
    0x07: spray
    0x08: bounce
    0x32: separation
    0x4d: skittles
    0x4e: candy_crush
    0x4f: fusion
    0x50: torch
    0x51: shiny
