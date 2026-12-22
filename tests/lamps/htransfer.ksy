meta:
  id: htransfer
  title: A test-only lamp with A4 uploads
  endian: le
  imports:
    - /protocol/blocks/effect_bodies
    - /protocol/blocks/framing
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
        type: ack_reply(header)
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
  ack_reply:
    params:
      - id: protocol
        type: u1
    seq:
      - id: opcode
        type: u1
      - id: unknown_upload_prefix
        type: u1
        if: is_upload and (opcode == effect_bodies::upload_subtype::music_body.to_i or opcode == effect_bodies::upload_subtype::native_layers.to_i)
      - id: status
        type: u1
      - id: unknown_tail
        size-eos: true
    instances:
      is_upload:
        value: protocol == framing::prefix::byte_index_upload.to_i
      is_success:
        value: status == 0
      template_status:
        doc: Absolute byte 3 when byte 2 is a template upload prefix.
        value: unknown_tail[0]
        if: is_upload and opcode == effect_bodies::upload_subtype::layered_effect.to_i
      template_success:
        value: template_status == 0
        if: is_upload and opcode == effect_bodies::upload_subtype::layered_effect.to_i
