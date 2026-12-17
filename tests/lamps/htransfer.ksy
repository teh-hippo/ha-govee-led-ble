meta:
  id: htransfer
  title: A test-only lamp with A4 uploads
  endian: le
  imports:
    - /protocol/blocks/command_ack
    - /protocol/blocks/upload16
doc: A test-only upload receiver, with its subtype acknowledged after the final frame.
types:
  write:
    seq:
      - id: header
        type: u1
        valid: 0xa4
      - id: body
        size: _io.size - 2
        type: upload16::frame_body
      - id: checksum
        type: u1
  notify:
    params:
      - id: segment_count
        type: u1
      - id: segment_group_size
        type: u1
    seq:
      - id: header
        type: u1
        valid: 0xa4
      - id: body
        size: 18
        type: command_ack::ack(header)
      - id: checksum
        type: u1
  word_indexed_upload_body:
    seq:
      - id: header
        type: upload16::header
      - id: subtype
        type: u1
      - id: unknown_payload
        size-eos: true
