meta:
  id: part_info
  title: Request for the part switches packed into the device information
seq:
  - id: header
    contents: [0xaa, 0x07, 0x08]
  - id: padding
    size: 16
  - id: checksum
    type: u1
