meta:
  id: h1a43_status_reply
  title: Govee H1A43 AA status envelope (decode-only)
  endian: le
  imports:
    - ../govee_segment_page
    - h1a42_status_reply
doc: |
  Pact 1/3, firmware 1.01.07, hardware 3.08.01: 20 physical ICs and 15 logical
  segment records (4+4+4+3) over AA A5 pages 1..4. Segment records report
  relative brightness and rendered RGB, not native per-segment Kelvin.
  The byte after the AA 40 count is opaque: it carried 15 on this unit, but
  its meaning and its behaviour at other installed lengths are unverified.
  The shared colour-mode reply describes observed static Kelvin, scene codes
  and all sixteen music selector echoes; DIY reply compatibility is unverified.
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
        'aa_domain::power': h1a42_status_reply::power_body
        'aa_domain::brightness': h1a42_status_reply::brightness_body
        'aa_domain::colormode': h1a42_status_reply::colormode_body
        'aa_domain::fw_version': h1a42_status_reply::version_body
        'aa_domain::hw_version': h1a42_status_reply::hw_version_body
        'aa_domain::subordinate_20': h1a42_status_reply::version_body
        'aa_domain::subordinate_21': h1a42_status_reply::version_body
        'aa_domain::physical_ic_count': h1a42_status_reply::physical_ic_count_body
        'aa_domain::multi_effect': h1a42_status_reply::multi_effect_body
        'aa_domain::segments': govee_segment_page(15, 4, false)
  - id: checksum
    type: u1
enums:
  aa_domain:
    0x01: power
    0x04: brightness
    0x05: colormode
    0x06: fw_version
    0x07: hw_version
    0x20: subordinate_20
    0x21: subordinate_21
    0x40: physical_ic_count
    0xa3: multi_effect
    0xa5: segments
