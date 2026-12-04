meta:
  id: colour_segment_page
  title: Colour-only segment readback page
  endian: le
  imports:
    - shared_values
doc: |
  RGB records without brightness, answering the colour segment query. Records past the
  model's segment count and any trailing octets are retained, never interpreted.
params:
  - id: segment_count
    type: u1
  - id: group_size
    type: u1
seq:
  - id: group
    type: u1
    valid:
      min: 1
      max: (segment_count + group_size - 1) / group_size
  - id: colours
    type: shared_values::rgb
    repeat: expr
    repeat-expr: num_segments
  - id: unused
    size-eos: true
instances:
  num_segments:
    doc: Meaningful record count on this page.
    value: 'group * group_size <= segment_count ? group_size : segment_count - (group - 1) * group_size'
