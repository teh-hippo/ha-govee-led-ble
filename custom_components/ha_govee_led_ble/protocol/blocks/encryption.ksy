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
instances:
  v2_handshake_magic:
    value: '[0xe7, 0x11].as<bytes>'
  v2_iv_key_size:
    value: 8
  v2_nonce_size:
    value: 12
  v2_tag_size:
    value: 16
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
      - id: body
        size-eos: true
        type:
          switch-on: format
          cases:
            1: marker_format_1
            2: marker_format_2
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
