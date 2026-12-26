meta:
  id: bulk_status
  title: Indexed bulk device observations
  endian: le
doc: One query for several observations, and the names its reply uses for them. Each lamp's schema owns the reply.
enums:
  domain:
    0x01: power
    0x04: brightness
    0x05: colour_mode
    0x07: device_info
    0x11: sleep
    0x12: wake
    0x23: timers
    0x2c: source_mode
    0xa5: segments
    0x30: parts
    0x36: indexed_parts
    0x40: physical_ic_count
    0x41: power_on_behaviour
    0x42: source_parts
    0xa3: gradual
  mode:
    0x04: scene
    0x0a: diy
    0x0d: whole_static
    0x0f: rhythm_flag_music
    0x13: music
    0x14: big_endian_static
    0x15: static
    0x16: music_indicator
  device_info_kind:
    0x10: ble
    0x11: wifi
types:
  query:
    seq:
      - id: header
        contents: [0xac]
      - id: body
        type: query_body
      - id: checksum
        type: u1
  query_body:
    instances:
      capacity:
        value: 16
    seq:
      - id: command
        contents: [0x03]
      - id: num_domains
        type: u1
        valid:
          max: capacity
      - id: domains
        type: u1
        enum: domain
        valid:
          in-enum: true
        repeat: expr
        repeat-expr: num_domains
      - id: padding
        size: capacity - num_domains
