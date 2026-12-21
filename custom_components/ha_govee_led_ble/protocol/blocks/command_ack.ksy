meta:
  id: command_ack
  title: Command and upload acknowledgement body
  endian: le
  imports:
    - framing
    - effect_bodies
    - standard_commands
doc: |
  Body of an acknowledgement after its protocol byte. Ordinary 0x33 command
  replies and A3 subtype 04 uploads report status at absolute byte 2.
  A3 02 can be status then tail, or prefix then status then tail. The upload
  method selects one interpretation before sending, not whichever byte is zero. A3
  subtype 41 music and 58 native-layer uploads report status at absolute byte 3.
  Zero means success. Ordinary positive replies have direct-device evidence; A3
  and negative replies, suffixes, timing and other identities lack device
  evidence or owner qualification. Replies match protocol and command only. The
  upload prefix byte is not a transaction ID; one report shows it repeating the
  music mode, which remains unconfirmed, so the field keeps a neutral name. A
  delayed same-subtype acknowledgement during a later attempt is
  indistinguishable, so the later attempt waits for it first and drops it. An acknowledgement never establishes applied device state,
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
        if: is_upload and (opcode == effect_bodies::upload_subtype::music_body.to_i or opcode == effect_bodies::upload_subtype::native_layers.to_i)
      - id: module_setting
        doc: A module command (DreamView's 0x60) echoes its setting before the status, as the reference matches it.
        type: u1
        if: protocol == framing::prefix::command.to_i and opcode == standard_commands::command_op::dreamview_module.to_i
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
