meta:
  id: advertisement
  endian: be
  bit-endian: be
doc: |
  The manufacturer data a lamp broadcasts: the little-endian company ID's two
  bytes, then the payload.  A lamp's own data carries the magic 88 ec and its
  protocol ID (type, code).  Broadcast version 0 carries no usable protocol ID.
  The tail stays opaque.
seq:
  - id: unknown_flag_high
    type: b1
  - id: encrypted
    type: b1
  - id: unknown_flags_middle
    type: b2
  - id: broadcast_version
    type: b4
  - id: magic
    size: 2
  - id: protocol_type
    type: u2
  - id: protocol_code
    type: u1
  - id: unknown_tail
    size-eos: true
