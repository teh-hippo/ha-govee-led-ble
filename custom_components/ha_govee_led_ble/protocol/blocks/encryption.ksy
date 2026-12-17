meta:
  id: encryption
  endian: be
doc: |
  Characteristic 2b12 marker and versioned session encryption envelopes.
enums:
  encryption_version:
    0: plaintext
    1: v1
    2: v2
  v2_handshake_kind:
    0: response
    1: request
  marker_format:
    1: version_only
    2: with_protocol_id
  v1_handshake_step:
    1: session_key
    2: confirm
instances:
  v1_handshake_magic:
    value: 0xe7
  v1_key_size:
    value: 16
  v1_random_size:
    value: 17
  v2_handshake_magic:
    value: '[0xe7, 0x11].as<bytes>'
  v2_iv_key_size:
    value: 8
  v2_nonce_size:
    value: 12
  v2_tag_size:
    value: 16
  v2_split_tag_size:
    value: 12
  v2_split_chunk_size:
    value: 20
  v2_split_handshake_magic:
    value: '[0xe7, 0x19].as<bytes>'
  v2_split_data_magic:
    value: '[0xe7, 0x1a].as<bytes>'
  v2_split_final:
    value: 0xff
  v2_sku_size:
    value: 5
  v2_mac_size:
    value: 6
  v2_counter_size:
    value: 4
types:
  marker:
    seq:
      - id: format
        type: u1
        enum: marker_format
      - id: body
        size-eos: true
        type:
          switch-on: format
          cases:
            'marker_format::version_only': marker_format_1
            'marker_format::with_protocol_id': marker_format_2
  marker_format_1:
    seq:
      - id: version
        type: u1
      - id: unknown_tail
        size-eos: true
  marker_format_2:
    seq:
      - id: version
        type: u1
      - id: fast_connect
        type: u1
      - id: protocol_type
        type: u2
      - id: protocol_code
        type: u1
      - id: unknown_tail
        size-eos: true
  v1_request:
    doc: A handshake request before the communication key encrypts it.
    seq:
      - id: magic
        type: u1
        valid: _root.v1_handshake_magic
      - id: step
        type: u1
        enum: v1_handshake_step
      - id: random
        size: _root.v1_random_size
      - id: checksum
        type: u1
  v1_reply:
    doc: A handshake reply after the communication key decrypts it.
    seq:
      - id: magic
        type: u1
        valid: _root.v1_handshake_magic
      - id: step
        type: u1
        enum: v1_handshake_step
      - id: body
        size: _root.v1_random_size
        type:
          switch-on: step
          cases:
            'v1_handshake_step::session_key': v1_session_key
      - id: checksum
        type: u1
  v1_session_key:
    seq:
      - id: key
        size: _root.v1_key_size
      - id: unknown_padding
        size-eos: true
  v2_handshake_prefix:
    seq:
      - id: magic
        size: 2
        valid: _root.v2_handshake_magic
      - id: unknown_tail
        size-eos: true
  v2_request_header:
    seq:
      - id: magic
        size: 2
        valid: _root.v2_handshake_magic
      - id: kind
        type: u1
        enum: v2_handshake_kind
        valid: v2_handshake_kind::request
      - id: nonce
        size: _root.v2_nonce_size
      - id: tag_length
        type: u1
  v2_request:
    seq:
      - id: header
        type: v2_request_header
      - id: sealed
        size: _root.v2_iv_key_size + header.tag_length
  v2_response_header:
    seq:
      - id: magic
        size: 2
        valid: _root.v2_handshake_magic
      - id: kind
        type: u1
        enum: v2_handshake_kind
        valid: v2_handshake_kind::response
      - id: nonce
        size: _root.v2_nonce_size
  v2_response:
    seq:
      - id: header
        type: v2_response_header
      - id: sealed
        size: _root.v2_iv_key_size + _root.v2_sku_size + _root.v2_mac_size + _root.v2_tag_size
  v2_identity:
    seq:
      - id: iv_key
        size: _root.v2_iv_key_size
      - id: sku
        size: _root.v2_sku_size
      - id: mac_wire_order
        size: _root.v2_mac_size
  v2_counter:
    seq:
      - id: value
        type: u4
  v2_frame:
    seq:
      - id: counter
        type: v2_counter
      - id: sealed
        size-eos: true
  v2_split_handshake_header:
    params:
      - id: expected_kind
        type: u1
    seq:
      - id: magic
        size: 2
        valid: _root.v2_split_handshake_magic
      - id: kind
        type: u1
        valid: expected_kind
      - id: count
        type: u1
        valid: 'expected_kind == 1 ? 2 : 3'
      - id: nonce
        size: _root.v2_nonce_size
      - id: tag_length
        type: u1
        valid: _root.v2_split_tag_size
        if: expected_kind == 1
  v2_split_data_header:
    seq:
      - id: magic
        size: 2
        valid: _root.v2_split_data_magic
      - id: count
        type: u1
        valid: 2
      - id: counter
        type: v2_counter
