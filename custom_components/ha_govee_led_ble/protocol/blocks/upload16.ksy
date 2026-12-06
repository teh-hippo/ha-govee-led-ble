meta:
  id: upload16
  title: A4 upload framing with sixteen-bit indices
  endian: le
doc: |
  A4 frames carry a little-endian index, payload and XOR checksum. The first
  payload is marker 01, a sixteen-bit frame count and subtype. The final index
  is FFFF; its frame is short when the payload does not fill it. An upload
  fitting in the first frame has a separate four-byte terminator.
types:
  header:
    seq:
      - id: marker
        contents: [0x01]
      - id: frame_count
        type: u2
        valid:
          min: 2
  frame_body:
    seq:
      - id: index
        type: u2
      - id: body
        size-eos: true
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
