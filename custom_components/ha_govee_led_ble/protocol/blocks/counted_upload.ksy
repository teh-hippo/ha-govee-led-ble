meta:
  id: counted_upload
  title: A1 02 multi-frame upload framing
  endian: le
  imports:
    - framing
doc: |
  An upload is a run of 20-byte A1 frames: A1, the command 02, a frame index,
  16 payload bytes and an XOR checksum. Frame 0 carries the number of data frames,
  data frames count up from 1, and frame 0xff ends the upload. Reassembled data
  frames hold the body, zero-padded to whole frames.
types:
  frame_body:
    doc: One frame after its A1 byte, without the checksum.
    seq:
      - id: command
        contents: [0x02]
      - id: index
        type: u1
      - id: payload
        size: 16
        type:
          switch-on: index
          cases:
            0: start
            'framing::final_index::byte_index.to_i': end
  start:
    seq:
      - id: data_frames
        type: u1
        valid:
          min: 1
      - id: padding
        type: u1
        valid: 0
        repeat: eos
  end:
    seq:
      - id: padding
        type: u1
        valid: 0
        repeat: eos
