meta:
  id: h6020_status_reply
  title: Govee H6020 lighting status
  endian: le
  imports:
    - govee_segment_page
    - status_reply
    - govee_common
doc: |
  H6020 exact-SKU app lighting readback: AA05/01 returns mode and Kelvin or
  selectors; AA A5 reads six logical positions in two groups of three
  brightness/RGB records. Unknown suffix bytes remain opaque.
seq:
  - id: header
    contents: [0xaa]
  - id: domain
    type: u1
    enum: aa_domain
  - id: body
    size: 17
    type:
      switch-on: domain
      cases:
        'aa_domain::power': power_body
        'aa_domain::brightness': brightness_body
        'aa_domain::colormode': colormode_body
        'aa_domain::segments': govee_segment_page(6, 3, false)
  - id: checksum
    type: u1
enums:
  aa_domain:
    0x01: power
    0x04: brightness
    0x05: colormode
    0xa5: segments
  color_mode:
    0x04: scene
    0x0a: diy
    0x13: music
    0x15: static
types:
  power_body:
    seq:
      - id: is_on
        type: u1
      - id: unknown_tail
        size-eos: true
  brightness_body:
    seq:
      - id: brightness_pct
        type: u1
      - id: unknown_tail
        size-eos: true
  colormode_body:
    seq:
      - id: mode
        type: u1
        enum: color_mode
      - id: mode_body
        size: 16
        type:
          switch-on: mode
          cases:
            'color_mode::static': status_reply::cm_static
            'color_mode::scene': cm_scene
            'color_mode::diy': govee_common::diy_selector
            'color_mode::music': music_selector
  cm_scene:
    seq:
      - id: scene_id
        type: u2
      - id: music_code
        type: u2
      - id: unknown_tail
        size-eos: true
  music_selector:
    seq:
      - id: mode_id
        type: u1
      - id: sensitivity
        type: u1
      - id: unknown_tail
        size-eos: true
