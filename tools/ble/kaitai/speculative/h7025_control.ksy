meta:
  id: h7025_control
  title: Govee H7025 ordinary three-state power-on setting
  endian: le
  imports:
    - h6097_control
doc: |
  SPECULATIVE: H7025 three-state power-on policy writes 33 41 02 <state>
  (previous/on/off) and queries AA 41 00 without a query selector.
  Replies use AA 41 <open_flag> <state> via h607c_control::power_on_state
  in h7025_status_reply, where open_flag is independent of the state byte.
  Unknown state values and suffixes remain opaque; hardware confirmation is
  still pending.
seq:
  - id: header
    contents: [0x33]
  - id: opcode
    type: u1
    enum: command
    valid: command::power_on_behaviour
  - id: body
    size: 17
    type: h6097_control::power_on_command
  - id: checksum
    type: u1
enums:
  command:
    0x41: power_on_behaviour
types:
  power_on_query:
    seq:
      - id: header
        contents: [0xaa, 0x41, 0x00]
      - id: unknown_tail
        size: 16
      - id: checksum
        type: u1
