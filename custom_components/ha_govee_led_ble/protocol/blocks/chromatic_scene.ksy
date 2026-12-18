meta:
  id: chromatic_scene
  title: Chromatic scene with one speed for the effect
seq:
  - id: marker
    contents: [0x50]
  - id: effect
    type: u1
  - id: speed
    type: u1
  - id: settings
    size-eos: true
