meta:
  id: lamp_reports
  title: Changes a lamp reports unasked
  endian: le
doc: Names for what a lamp sends unasked after a change. Each lamp's schema owns the messages.
enums:
  report:
    0x20: brightness
    0x21: physical_ic_count
    0x22: installed_light_count
    0x30: detail
    0x31: breathing
    0x40: members
    0x60: dreamview
    0x70: speaker
    0xa4: remote_pairing
  detail_kind:
    0x12: white_balance_complete
    0x01: light_status
    0x03: hdmi_input
  dreamview_kind:
    0x01: switch
