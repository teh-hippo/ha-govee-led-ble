meta:
  id: upload
  title: A3 multi-frame upload framing
  endian: le
doc: |
  An upload is a run of 20-byte A3 frames: A3, a frame index (0xff on the final
  frame), 17 payload bytes and an XOR checksum. Reassembled payload bytes start
  with header and subtype, then the body, zero-padded to frame_count * 17.
types:
  header:
    seq:
      - id: marker
        contents: [0x01]
      - id: frame_count
        type: u1
        valid:
          min: 2
  frame_body:
    doc: One frame after its A3 byte, without the checksum.
    seq:
      - id: index
        type: u1
      - id: body
        size: 17
        type:
          switch-on: index
          cases:
            0: start
  start:
    seq:
      - id: header
        type: header
      - id: subtype
        type: u1
      - id: content
        size-eos: true
