meta:
  id: remote_pairing
  title: A lamp's pairing with its own handheld remote
  endian: le
doc: |
  20-byte command frame that starts a pairing, forgets the remote or ends a pairing nobody completed. The final byte is
  the XOR of bytes 0 through 18. This root is the shape the shared writer builds: each SKU schema declares what it
  accepts, and reads the reply and the report itself.
seq:
  - id: header
    contents: [0x33]
  - id: opcode
    type: u1
    enum: command_op
  - id: body
    size: 17
    type:
      switch-on: opcode
      cases:
        'command_op::pair': pair_cmd
        'command_op::leave': leave_cmd
  - id: checksum
    type: u1
enums:
  command_op:
    0xa4: pair
    0xa6: leave
types:
  pair_cmd:
    seq:
      - id: start
        doc: 1 waits for a button on the remote, 0 forgets the paired remote.
        type: u1
        valid:
          max: 1
      - id: padding
        type: u1
        valid: 0
        repeat: eos
  leave_cmd:
    seq:
      - id: padding
        type: u1
        valid: 0
        repeat: eos
