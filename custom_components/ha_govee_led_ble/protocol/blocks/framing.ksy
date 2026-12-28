meta:
  id: framing
  title: Bluetooth frame headers and upload terminators
enums:
  prefix:
    0x33: command
    0xaa: query
    0xac: bulk
    0xee: report
    0xa1: counted_upload
    0xa3: byte_index_upload
    0xa4: word_index_upload
  final_index:
    0xff: byte_index
    0xffff: word_index
