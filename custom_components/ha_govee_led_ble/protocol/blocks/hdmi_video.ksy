meta:
  id: hdmi_video
  endian: le
seq:
  - id: header
    contents: [0x33, 0x05, 0x00]
  - id: mode
    type: selector
  - id: padding
    size: 10
  - id: checksum
    type: u1
types:
  selector:
    seq:
      - id: reserved
        contents: [0]
      - id: effect
        type: u1
        valid:
          any-of: [8, 9]
      - id: saturation
        type: u1
        valid:
          max: 100
      - id: sound_effects
        type: u1
        valid:
          max: 1
      - id: source
        contents: [2]
      - id: softness
        type: u1
        valid:
          max: 100
