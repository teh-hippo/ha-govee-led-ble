# Effect Studio guide

Effect Studio is a Home Assistant sidebar panel showing your device's available effect controls.
Explore built-in scenes, create effects with colours and layers, tune music and camera/video settings, and preview changes live before saving.
Where offered, enable **Register Effect Studio panel** in the light's setup or options to add the panel.

## Permissions

Studio follows Home Assistant permissions for each light.
Read permission allows viewing; control permission also allows Apply and Live preview.
Shared library and default changes remain administrator-only.

## Live preview and Apply

Live preview runs only while the light is on.
Applying a music effect does not turn the light on.  Choosing it in the light's **Effect** list does.
Turning Live off stops previewing and leaves both the light and draft as they are.
If Live fails, Studio tells you when nothing was sent or the light may have changed.  In the latter case, check the light before retrying.
Leaving the editor does not restore the light.
If something else changes the light's colour or effect, the next Live edit stops Live and Studio says why.
A successful Apply or newer light command takes over from Live.
Undo edits the draft, Save stores it and Apply changes the light.
On H70C2, changing only sensitivity in a confirmed Live preview keeps the uploaded music settings on the lamp,
except for Energic, Rhythm, Spectrum and Rolling.  After reconnecting, Studio sends the full settings again.
**Effect off** restores a known static appearance only when the light accepts a static colour command.

## External Edit

The light shows **External Edit** when Home Assistant cannot identify the active custom design.
This can happen after reconnecting even if Studio started the effect.
The light may report only a number, and several designs can use the same number.
To play a particular saved design, apply it again from Studio.
See [known limits](known-problems.md) for what the light cannot report.

## Editors

On H1A42, H1A43, H6102, H6117, H6125, H6127, H6144, H612A, H617A, H617C, H617E, H617F, H618A, H619A, H61E5 and H61F5,
**Effects** offers 13 layer templates across seven families.
H70C2 offers one template from each family.
A template opens on the settings its own light offers: colours, and where it has them background, speed, brightness, star
size or direction.  Its layers are not edited one by one.  A saved template reopens on the same settings and follows the
light's current length.
Colorful meteor2 and Colorful meteor shower2 start near the far end of the strip.  Bloom2 and Stack2 move the other way.
Variants share a playback number, so the strip cannot report which variant is playing.

**Speed** has no unit.  Higher is faster, but the light sets the real timing for each effect, so previews show only a relative pace.
Frame durations are real seconds.
While you edit, switching effect or style keeps the speed and colours you changed; the rest take the new choice's starting values.

In the layer editor, fill patterns and move distance are limited by the area's size.  Studio lowers values that no longer fit
in your own effects when you open them or change the area.  An effect you apply without opening it is sent as saved.

### Edit a built-in scene

Speed, direction and **Colour** are settings of the scene.  **Save** keeps them for that scene on this light.
Changes to a scene's own colours or layers never replace it.  **Save As** keeps them as a new scene, which names the one it came from.

- Scenes with a list of colours take as many as the light's own scenes use.  Scenes with a colour in each step keep their number of steps.
- Layered scenes grow to the most layers, colours and brightness patterns that the light's own scenes use.
- Other scenes say whether the light stores them or Home Assistant sends them.  Their contents cannot be edited.

### Scene colour

On a built-in scene with colours of its own, **Colour** shifts its hues in twelve steps.
H6006, H6008, H600A, H600B, H6093, H6138, H6139, H613B, H613C, H613D, H613E, H6159, H6179, H6181, H6182 and H6195 do not offer it.

### Retained music

**Edit retained device music** changes the last complete preset Studio sent for the active music mode.
It does not read the preset back from the lamp.  If the mode has changed, reopen the current effect before editing.
On H607C, changing the pole or base in paired music keeps the separate palettes for both parts.

### Palettes and bulb looks

H607C paired palettes start with both pole and base.  Choose **Remove base** for a pole-only effect or **Add base** to restore the default base without changing the pole.

H1AB2 has the same fourteen choices in Basic and Mixed.  In older drafts, choose something else for Music, Crossing or Twinkle's Subsection style before applying.
Twinkle offers Whole and Cycle.

Where Dyeing is available, choose the direction and set **Line width** to Narrow, Medium (default) or Wide.

On H7046, **Canvas → New** offers ten positions for grouped effects.  Direct colour controls address all 20 bulbs separately.

1. Select a bulb to edit it.  Tick more bulbs, drag across a run of them or tick **All** to change several together.
2. Choose **Off**, **One colour**, **Three colours**, **Effect** or **Draw**.  Its settings appear underneath.
3. Choose **+** under **Saved looks** to keep a look, or pick one listed there to use it.  Each type lists its own.

A saved look you change is marked `*`.  Its save button updates it everywhere it is used; saving only the effect keeps the change in that effect.
Deleting a look keeps its appearance in the open effect, including when an automation runs it.  Other saved effects that used it show warm white instead.
Saved **Effect** looks also appear under **Effects**, where they run on the whole light.
**Undo** cannot reverse saving, renaming or deleting a look.
Live, Apply and automations use the latest compatible look.  If a revision is incompatible, the effect uses its embedded copy.

### Canvas

On segmented lights, choose **Canvas** to set a colour for each segment and save the full layout.
New canvases and **Clear all** set every segment Off (black), so you can paint only the segments you want lit.
Recall a saved canvas with Studio **Apply**, the light's **Effect** list, or the `ha_govee_led_ble.apply_custom_effect` service.
It sets static segment colours rather than starting an animation.

### Drawings, Spatial motions and projections

For effects that need a number, Studio reserves one on the selected light in Home Assistant when you save.
Saving does not write to the light.  Applying the same design to another light assigns a number there on first use.
Editing a design keeps its number reserved, even if the new effect type does not use it.
Switching back reuses that number.  To free the design's numbers on all lights, delete it from the shared library.
Deletion does not erase the design from the light.  Uploads can replace designs written by another app.

On H6020, H6022, H60A6, H7046 and H70B1 drawings, **Gradient** fills cells with two or three colours, starting with red,
green and blue.  The directions offered depend on the light and the cells.

## Model notes

### Bulbs: H6006, H6008, H600A and H600B

The H6006 is a single E27 Smart LED Bulb with dimming, RGB colour, 2700–6500 K white, built-in scenes and custom whole-bulb palette effects.
The H6008 Smart LED Bulb is a single RGBWW bulb with whole-bulb dimming, RGB colour, 2700–6500 K white, built-in scenes and custom palette effects.
On these bulbs, choose **Single** to animate the whole bulb with Gradient, Jumping, Twinkle or Breathe, or **Multi** to mix styles.

### Strips: H613B, H613C, H613D, H613E, H6144, H6159 and H6195

The H613B (10 m), H613C (15 m), H613D (20 m) and H613E (30 m) are Bluetooth RGB LED strips without independently controlled sections.
Power, brightness, colour, scenes, music and palette effects apply to the whole strip.
Pick a scene or onboard music mode from the light's **Effect** list.
In Studio, use **Basic** or **Mixed** to make a whole-strip palette effect.
Before firmware 1.03.00, protocol 65535/255 offers seven scenes.
Protocols 10/1 and 10/2 offer the full catalogue even on earlier firmware.

The H6195 Smart Multicolour Strip Light controls both 10 m RGB strips together, including white tones from 2000 to 9000 K.
Its whole-light palette editor, also used on H6159, offers Fade, Jumping and Twinkle, separately or combined.
Use the light's effect list for scenes and onboard music available on your controller.

H6144 is a two-strip RGBIC light with two 5 m strips, 50 lights and 15 colour sections.
It offers power, brightness, RGB colour, colour temperature, scenes, music and section colour controls.
Section brightness requires non-zero firmware and hardware versions.
On 1.x hardware it also requires hardware 1.00.01 or later and firmware 1.06.00 or later.

### TV backlights: H605C, H6097 and H6099

In **Day and Night** music mode, adjust **Speed** from 1 to 12 on H6097 or 1 to 10 on H6099 and toggle **Gradient**.
Previously saved profiles still play the same way.

On H605C, choosing **Movie** or **Game** in the light's **Effect** list after using static colour resumes the last video settings Home Assistant read from the backlight.
If Home Assistant has not read video settings since it started, the first selection uses the initial settings.
If the reported firmware or hardware changes, Home Assistant needs a new video reading before it can resume the old mode.
To apply specific settings regardless of the last reading, apply a complete saved video profile instead.

On H605C, H6097, H6099, H66A0 and H8604, setting a segment's brightness changes its whole group: 1–3, 4–7, 8–10 or 11–14.
Colour remains individually selectable, and so does colour temperature where the light offers it.

### Lamps and ceiling lights: H6020, H6022, H60A6, H60B0 and H60B2

On H60B2, turn on the bottom, middle or top light to wake just that head.
Turning off the last head turns off the lamp.  Use the main light to switch all three heads together.

On H6020, a drawing layer moved between the top and base keeps its effect.
On H60A6, choose **Spatial** for Flow, Diffuse, Gather, Scanning, Breathe, Gradient Block, Fade or Spin.
Spin 1 and Spin 2 send meteors around the ring; set their lights, trail length and duration.
Each Spatial motion also has a background colour, blue by default.
Choose **Paint** instead to colour individual positions.
Choose **Canvas layers and frames** for Graffiti: up to five painted layers, shown together or in turn, each with its own motion, speed and brightness.
Each canvas row is one ring, from the centre outwards.
Frames last 0.1 to 0.9 seconds in tenths, or 1 to 30 whole seconds.
On H60A6 protocols 1/2, 1/3 and 1/4, the sections of Back light take colour, and on 1/3 and 1/4 colour temperature.
The brightness slider of Main light adjusts the whole lamp.  Home Assistant also shows one for Back light, but using it gives an error.
To dim sections, use the [`set_segment_brightness` action](../README.md#automation-actions).

H60B0 offers the lamp's own Basic effects as fades, depending on its controller.
On protocol 1/1 and 1/2, choose Gradient, Breathe, Twinkle, Rainbow, Graffiti, Flow, Alternate, Gleam, Cover or Colorful for the whole light, or **Side gradient**.
On protocol 1/3, choose any of those ten, Diffuse or Meteor for the side, or **Top gradient**.
Graffiti, Gleam and Diffuse accept a single colour; the others need two.  Cover turns clockwise or anticlockwise, and Gleam has a background colour.
On protocol 1/3, Top breathe, Top twinkle and Top jumping also accept a single colour, and Meteor can be colourful with or without a top effect.

H6022 offers eleven Basic choices across Breathe, Gradient, Fire, Rainbow, Dream, Graffiti and Gleam, without Mixed.
Gradient and Rainbow need at least two colours.  Only Rainbow, Dream and Graffiti allow speed zero.
H6022 music sets Energic and Rhythm to Dynamic or Soft, and turns Gradient on or off for the other modes except Meteor shower.
Light Waves and Dandelion move up or down, and Meteor shower left or right.  Spectrum needs at least three colours;
Light Waves, Color Painting and Dandelion need two.

On H6020, H6022 and H70B1, **Draw on grid** and **Canvas layers and frames** open the same drawing editor.
Choose **Canvas** to show layers together or **Animation** to play frames in sequence.
New layers start blank.  **Clear layer** removes only that layer's paint, leaving the shared background and other layers intact.
H6020 also offers background and foreground layers around a sequence, and Spatial motions with adjustable patterns.

### Star Light Projector: H6093

Choose a projection preset under **Effects**, or open **Advanced** to control Stars and Aurora independently.
Saved projections are separate from the projector's first-use initialisation.

**Initialise projector** turns the lamp and its projection on at full brightness and replaces the appearance with blue aurora and stars.  It never runs automatically.
Do not automate it after a restart.  On protocol 1/1, individual Stars and Aurora edits read the current appearance from the lamp.
On 1/2 and 2/1, they edit the last look edited in Home Assistant, starting from green and blue aurora with flickering, moving stars.
Initialising does not change that look.
Turn projection on in native appearance mode to edit the stars and aurora independently.
Keep at least one source on during live edits.  To turn both off, use **Projection**, or the main light to turn off the sound as well.
Later protocols do not report a complete appearance.  Selecting a local sound starts it; playback and speaker volume are separate controls.

### Outdoor and curtain lights: H7025, H7046, H705F and H70B1

On H7025, music modes start from defaults for one string of 15 bulbs.
**Flow** offers forward or reverse movement in one to three groups, and **Day and Night** offers one to three pieces.

On H7046, numbered palettes offer preset styles.  Choose **Dream** to set a background color and turn on **Sync** for the bulbs.
Bulb previews move up, down or both ways as the chosen style does; other effects only change colour in the preview.
On H7046 controllers with protocol 1/2 or 1/3, **Draw** lets you paint the 55 lights inside a bulb and combine up to three layers or animation frames.
Protocol 1/1 cannot draw.  There, **Canvas → New** gives each of the 20 bulbs one still colour, or three blended from top to bottom,
and **Canvas → Effect per bulb** gives bulbs their own effects.  Canvases of 20 separate bulbs saved earlier still work on every protocol.

The H705F Govee Permanent Outdoor Lights 2 (150 ft) is a string of RGB and white lights for mounting along eaves.
Nine strings of 12 lights form up to 27 colour sections.  Use **Paint** for individual lights, or **Canvas** for static section colours.
The **Gradient** switch blends neighbouring sections.
The **Splicing brightness settings** configuration select chooses Fixed brightness or Smart brightness, independently of the light's brightness level.
Where the light reports a compatible controller and layout, choose **Multi-Layered → Scene groups** in Effect Studio to run a built-in scene on each group at the same time.
Choose a scene for every reported group.  The list uses the lamp's scene groups, not its 27 colour sections, and saved assignments stay in Home Assistant.
Below the assignments, **Edit scene-group layout** splits, merges, resizes or reverses the groups, then saves the layout to the light only when you choose **Save layout to light**.
Each group needs at least one light.  You can split a group of ten or more lights until you have five groups.
Apply and Live never change the layout.

On a single H70B1 curtain, draw on a 20 × 26 grid with up to five layers or frames.
**Default frame duration** sets the time for new frames.  Use **Apply to all frames** to change existing timings too.
Each frame starts at 0.5 seconds unless you change the default.  **Effect Speed** controls movement or flashing
within a frame, not the time before the next frame.  Choose **Still** for no movement.
**Play** previews frame order and timing locally, without simulating movement or brightness or writing to the light.
**Apply speed, effect and duration changes to all layers** copies each of those changes to every layer.
On H70B1, **Advanced → Import GIF** crops a GIF of up to 4 MB to the 20 × 26 grid and keeps its frame timing.
Frames shorter than 20 ms last 100 ms.
**Zoom**, **Horizontal position** and **Vertical position** choose the part of the picture.  Saved effects keep the cropped frames, so choose the GIF again to change the crop.
The curtain takes one upload of about 4.9 KB of pictures.
Studio keeps as many frames as fit, spread evenly through the GIF, each lasting until the next.
Plain pictures fit about 60 frames, and detailed ones fewer.
**Smudge** plays up to eight colours as **Graffiti** or **Cover**.  **Cover** also offers **Colorful** and an up or down **Direction**.
**Undulate** plays as **Ribbon**, **Mountain Peak**, **Flame** or **Double Helix**.  Mountain Peak sets the **Max Point**, **Frequency** and whether the waves share a colour.
Ribbon sets where its blocks start across the curtain, their **Color Block Length**, **Frequency** and **Colour**, and its **Y-axis Range**.
The range spans at least 10 rows and 5 more than the block length.  With **Group Effect** set to **Individual**, a second group has its own settings and **Group 2 colors**.
Flame rises or falls, and Double Helix sets its **Frequency** and **Trail Effect**.
**Spin** plays as **Lollipop** or **Windmill** with a **Quantity of equal parts** from 2 to 10.  Windmill turns around the **Mid-point Location**: a corner or the centre of the curtain.
With one colour, Spin keeps three portions round the centre.
**Flow** plays as **Flexing**, **Rippling**, **Rise & Fall** or **Alternate**, each with a **Direction**.
Flexing and Alternate offer **Up-and-down Gathering**, **Left-and-right Gathering** and **Gathering/Diffusion** around a point.  Rippling and Rise & Fall move up, down, left or right, or **Gather** into a point or **Diffuse** out of one.
A point direction also sets the **Shape** and one of nine **Mid-point Location** positions.
Flexing sets **Progressive Brightness**, Rippling sets the **Color Block Length** and Rise & Fall sets **Circuit**.  Rippling, Rise & Fall and Alternate offer a **Gradient Effect**.
**Random** plays as **Bouncing Ball**, **Bloom**, **Greedy Snake**, **Candy Crush**, **Fireworks** or **Bounce**.
Bouncing Ball sets up to three balls and a **Trail Effect**.  Greedy Snake sets up to 15 beans.  Candy Crush takes 3 to 8 colours and sets a **Rectangle Size**.
Bloom sets the **Radius**, **Bloom All**, up to ten blooms, the **Colour** and a **Brightness** from 1 to 15.
Bounce draws up to three round, rectangular or rhomb shapes with a **Shape Radius** of 3 to 6, solid or outlined.
Fireworks has no speed.  Bloom and Fireworks play on a **Background color**, the dimmest white unless another is chosen.
**Stacking** plays as **Layer**, **Fill**, **Fade** or **Release** with the Layer directions, **Color Block Length** and **Gradient Effect**.
Fade and Release also choose whether the blocks share a **Colour**.
**Linearity** plays as **Pixel**, **Splice**, **Padding** or **Vibrate**, snaking from a corner or converging and spreading in either rotation.
Pixel, Splice and Vibrate set a **Color Block Length** of 10 to 50 in steps of 10.  Pixel and Splice offer a **Gradient Effect**.
Splice also chooses whether the blocks share a **Colour**, and Padding sets **Progressive Brightness**.
