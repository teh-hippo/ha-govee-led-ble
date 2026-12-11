meta:
  id: command_ack
  title: Command and upload acknowledgement body
  endian: le
doc: |
  Body of an acknowledgement after its protocol byte. Ordinary 0x33 command
  replies and A3 subtype 02/04 uploads report status at absolute byte 2; A3
  subtype 41 music and 58 native-layer uploads report status at absolute byte 3.
  Zero means success. Ordinary positive replies have direct-device evidence; A3
  and negative replies, suffixes, timing and other identities lack device
  evidence or owner qualification. Replies match protocol and command only. The
  upload prefix byte is not a transaction ID; one report shows it repeating the
  music mode, which remains unconfirmed, so the field keeps a neutral name. A
  delayed same-subtype acknowledgement during a later attempt is
  indistinguishable. An acknowledgement never establishes applied device state,
  and an attempted upload is not replayed after an uncertain result. Structural
  reuse by other SKUs is not qualification.
types:
  ack:
    params:
      - id: protocol
        type: u1
    seq:
      - id: opcode
        type: u1
      - id: unknown_upload_prefix
        type: u1
        if: is_upload and (opcode == 0x41 or opcode == 0x58)
      - id: module_setting
        doc: A module command (DreamView's 0x60) echoes its setting before the status, as the reference matches it.
        type: u1
        if: protocol == 0x33 and opcode == 0x60
      - id: status
        type: u1
      - id: unknown_tail
        size-eos: true
    instances:
      is_upload:
        value: protocol == 0xa3
      is_success:
        value: status == 0
