meta:
  id: segment_page
  title: Segment readback page
  endian: le
  imports:
    - shared_values
doc: |
  Brightness and colour by segment. A page can have more slots than segments;
  the unused bytes are kept but never read as segments.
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
  - id: segments
    type: segment_record
    repeat: expr
    repeat-expr: num_segments
  - id: unused
    doc: Bytes of the slots without a segment, zero or not.
    type: u1
    repeat: expr
    repeat-expr: (4 - num_segments) * 4
instances:
  num_segments:
    doc: Meaningful record count, independent of unused wire slots and record values.
    value: 'group * group_size <= segment_count ? group_size : segment_count - (group - 1) * group_size'
types:
  segment_record:
    seq:
      - id: brightness
        type: u1
      - id: colour
        type: shared_values::rgb
