meta:
  id: hmatrixscene
  title: Test-only matrix scene receiver
  endian: le
  imports:
    - /protocol/blocks/matrix_layers
    - /protocol/blocks/selectors
    - /protocol/blocks/upload
types:
  write:
    seq:
      - id: header
        type: u1
        valid:
          any-of: [0x33, 0xa3]
      - id: body
        size: 18
        type:
          switch-on: header
          cases:
            0x33: selector
            0xa3: upload::frame_body
      - id: checksum
        type: u1
  selector:
    seq:
      - id: prefix
        contents: [0x05, 0x04]
      - id: body
        type: selectors::scene_activate
  upload_body:
    seq:
      - id: header
        type: upload::header
      - id: prefix
        contents: [0x58, 0x5a]
      - id: body
        type: matrix_layers
      - id: padding
        type: u1
        valid: 0
        repeat: eos
