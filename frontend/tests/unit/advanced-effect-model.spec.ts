import { expect, test } from "vitest";

import { advancedLayerLabels, adjustAppliedAreaLeftEdge, adjustAppliedAreaRightEdge, appliedAreaEffectiveWidth, appliedAreaSegments, appliedAreaWireBounds, cloneAdvancedContent, cloneLayer, cloneLayeredSceneContent, layerAppliedAreaSegments, moveAppliedArea, installAdvancedLayerLabels, layerBrightnessChoice, layerBrightnessType, withLayerBrightnessType, withAppliedAreaSegments } from "../../src/advanced-effect-model";
import { blankAdvancedContent, blankLayer } from "../advanced-content";
import type { AdvancedContent } from "../../src/types";
import { editableLayerLabels, updateAdvancedEditorContent } from "../../src/effect-editor-model";

test("blank advanced content contains an editable default layer", () => {
  const content = blankAdvancedContent();

  expect(content.layers).toHaveLength(1);
  expect(content.layers[0].area).toEqual({
    start_tenths: 0,
    width_tenths: 10,
  });
  expect(content.layers[0].brightness_patterns).toHaveLength(1);
  expect(content.layers[0].palette).toEqual([
    [255, 0, 0],
    [0, 0, 255],
  ]);
});

test("advanced and layered scene clones do not share nested state", () => {
  const source = blankAdvancedContent();
  installAdvancedLayerLabels(source, [7]);
  const advancedClone = cloneAdvancedContent(source);
  const scene = {
    kind: "scene_layered" as const,
    template: {
      scene_id: 1,
      effect_id: 2,
    },
    layers: source.layers ,
    speed_index: null,
    padding_len: 0,
  };
  const sceneClone = cloneLayeredSceneContent(scene);

  advancedClone.layers[0].palette[0][0] = 0;
  sceneClone.template.scene_id = 9;
  sceneClone.layers[0].area.start_tenths = 4;

  expect(source.layers[0].palette[0]).toEqual([255, 0, 0]);
  expect(scene.template.scene_id).toBe(1);
  expect(source.layers[0].area.start_tenths).toBe(0);
  expect(advancedLayerLabels(advancedClone)).toEqual([7]);
  expect(advancedLayerLabels({
    kind: "layered",
    layers: sceneClone.layers,
  })).toEqual([7]);
});

test("editing a layered scene clears its inherited speed preset", () => {
  const content = {
    kind: "scene_layered" as const,
    template: { scene_id: 1, effect_id: 2 },
    layers: [blankLayer()],
    speed_index: 2,
    padding_len: 0,
  };
  const edited = blankAdvancedContent();
  edited.layers[0].colour_speed = 87;

  expect(updateAdvancedEditorContent(content, edited)).toMatchObject({
    kind: "scene_layered",
    speed_index: null,
    layers: [{ colour_speed: 87 }],
  });
});

test("invalid layer metadata falls back to positional labels", () => {
  const content = blankAdvancedContent();
  content.layers.push(blankLayer());

  installAdvancedLayerLabels(content, [4, 4]);

  expect(advancedLayerLabels(content)).toEqual([1, 2]);

  installAdvancedLayerLabels(content, [255, 256]);
  expect(advancedLayerLabels(content)).toEqual([1, 2]);
});

test("applied area left edge resizes without moving the right edge", () => {
  expect(adjustAppliedAreaLeftEdge(8, 1, 10)).toEqual({
    start: 1,
    end: 8,
  });
  expect(adjustAppliedAreaLeftEdge(8, 3, 10)).toEqual({
    start: 3,
    end: 8,
  });
  expect(adjustAppliedAreaLeftEdge(8, 9, 10)).toEqual({
    start: 7,
    end: 8,
  });
  expect(adjustAppliedAreaLeftEdge(12, 4, 15)).toEqual({
    start: 4,
    end: 12,
  });
});

test("applied area right edge resizes without moving the left edge", () => {
  expect(adjustAppliedAreaRightEdge(3, 8, 10)).toEqual({
    start: 3,
    end: 8,
  });
  expect(adjustAppliedAreaRightEdge(3, 2, 10)).toEqual({
    start: 3,
    end: 4,
  });
  expect(adjustAppliedAreaRightEdge(3, 12, 10)).toEqual({
    start: 3,
    end: 10,
  });
});

test("applied area movement preserves width and stops at strip edges", () => {
  expect(moveAppliedArea(2, 8, 1, 10)).toEqual({ start: 1, end: 7 });
  expect(moveAppliedArea(2, 8, 9, 10)).toEqual({ start: 4, end: 10 });
  expect(moveAppliedArea(2, 8, -4, 10)).toEqual({ start: 0, end: 6 });
});

test("applied area segments preserve visual length while moving", () => {
  expect(appliedAreaSegments(0, 2, 15)).toEqual({
    start: 0,
    end: 3,
    length: 3,
  });
  expect(appliedAreaSegments(1, 2, 15)).toEqual({
    start: 1,
    end: 4,
    length: 3,
  });
  expect(appliedAreaSegments(8, 2, 15)).toEqual({
    start: 12,
    end: 15,
    length: 3,
  });
});

test("raw zero width remains encoded while displaying the full strip", () => {
  const layer = blankLayer();
  layer.area.width_tenths = 0;

  expect(appliedAreaEffectiveWidth(layer.area.width_tenths)).toBe(10);
  expect(layerAppliedAreaSegments(layer, 15)).toEqual({
    start: 0,
    end: 15,
    length: 15,
  });
  expect(cloneLayer(layer).area.width_tenths).toBe(0);
});

test("exact segment bounds survive clones while serialising nearest wire values", () => {
  const layer = withAppliedAreaSegments(blankLayer(), 2, 5, 15);

  expect(appliedAreaWireBounds(2, 5, 15)).toEqual({
    start: 1,
    end: 3,
  });
  expect(layer.area).toEqual({
    start_tenths: 1,
    width_tenths: 2,
  });
  expect(layerAppliedAreaSegments(layer, 15)).toEqual({
    start: 2,
    end: 5,
    length: 3,
  });
  expect(layerAppliedAreaSegments(cloneLayer(layer), 15)).toEqual({
    start: 2,
    end: 5,
    length: 3,
  });
  expect(JSON.parse(JSON.stringify(layer)).area).toEqual(layer.area);
});

test("template settings are copied whole and send no labels for layers they do not carry", () => {
  const draft: AdvancedContent = {
    kind: "layered", preset_id: 28, layers: [],
    template: { name: "Bloom1", settings: { "Bloom colours": [[1, 2, 3]], "Moving colours": [[4, 5, 6]], Brightness: 255 } },
  };
  const edited = cloneAdvancedContent(draft);
  (edited.template!.settings["Moving colours"] as number[][])[0][0] = 77;
  expect(draft.template!.settings["Moving colours"]).toEqual([[4, 5, 6]]);
  expect(editableLayerLabels(edited)).toBeUndefined();
  expect(editableLayerLabels(blankAdvancedContent())).toEqual([1]);
});

test("the two brightness types set the gradient and clear the other bit", () => {
  for (const [choice, gradient] of [false, true].entries()) {
    const layer = { ...blankLayer(), ...withLayerBrightnessType(gradient) };
    expect([layer.brightness_gradient, layer.unknown_type_low]).toEqual([gradient, 0]);
    expect(layerBrightnessChoice(layer)).toBe(choice);
  }
});

test("a brightness type that is neither choice is kept and named by its number", () => {
  for (const [gradient, number] of [[false, 1], [true, 3]] as const) {
    const layer = { ...blankLayer(), brightness_gradient: gradient, unknown_type_low: 1 };
    const copy = cloneLayer(layer);
    expect([layerBrightnessChoice(copy), layerBrightnessType(copy)]).toEqual([null, number]);
    expect([copy.brightness_gradient, copy.unknown_type_low]).toEqual([gradient, 1]);
    expect({ ...layer, ...withLayerBrightnessType(gradient) }.unknown_type_low).toBe(0);
  }
});
