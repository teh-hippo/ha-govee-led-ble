# Effect Studio guide

Effect Studio is a Home Assistant sidebar panel for your lights' effects.
Turn on **Register Effect Studio panel** in a light's options to show it.
It shows only what the selected light can do.

## Permissions

Viewing a light in Studio needs read permission.  Apply and Live need control permission.
Only administrators can change the shared library and the defaults.

## Live preview and Apply

- **Undo** edits the draft, **Save** stores it and **Apply** sends it to the light.
- **Live** sends each edit while the light is on.  Turning it off leaves the light and the draft as they are.
- Leaving the editor does not restore the light.
- Another command, or a successful Apply, takes over from Live.  Studio says why Live stopped.
- If Live fails, Studio says whether the light may have changed.  If so, check the light before retrying.
- Applying a music effect does not turn the light on.  Choosing it in the light's **Effect** list does.
- Picking another music effect may keep your sensitivity, style and colour.  Which are kept depends on the light.

## External Edit

The light shows **External Edit** when Home Assistant cannot tell which custom design is playing.
Lights report only a number, which several designs can share, so this can happen after reconnecting.
To play a particular saved design, apply it again.

## Editing

**Speed** has no unit.  Higher is faster, but the light sets the real timing, so previews show only a relative pace.
Frame durations are real seconds.

### Built-in scenes

**Save** keeps a scene's speed, direction and **Colour** for this light.  **Colour** shifts all its hues together.
Changing a scene's own colours or layers never replaces it.  Use **Save As** to keep them as a new scene.
Studio says when a scene's contents cannot be edited.

### Retained music

**Edit retained device music** changes the last preset Studio sent.  It does not read the preset back from the light.

### Saved looks

On lights whose bulbs can each look different, choose **+** under **Saved looks** to keep a bulb's look and use it elsewhere.

- A look you change is marked `*`.  Its save button updates it everywhere it is used; saving only the effect does not.
- Deleting a look leaves the open effect unchanged.  Other saved effects that used it show warm white instead.
- **Undo** cannot reverse saving, renaming or deleting a look.

### Canvas

**Canvas** sets a still colour for each segment.  New canvases start with every segment off.

### Saving and numbers

Lights store custom designs by number.  Studio picks the number for each light, and saving does not write to the light.
Applying a design can replace one that another app stored under the same number.
Deleting a design from the library does not erase it from the light.
