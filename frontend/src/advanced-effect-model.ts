import type {
  AdvancedContent,
  EffectLayer,
  FillParameter,
  FillPattern,
  LayeredSceneContent,
} from "./types";
import { clampInteger, clonePalette } from "./ui-utils";

const APPLIED_AREA_SEGMENTS = Symbol("applied-area-segments");
const LAYER_LABEL = Symbol("layer-label");
const PATTERNS_LEFT = Symbol("fill-patterns-left");

interface EffectLayerWithAppliedAreaSegments extends EffectLayer {
  [APPLIED_AREA_SEGMENTS]?: {
    segmentCount: number;
    start: number;
    end: number;
  };
  [LAYER_LABEL]?: number;
  [PATTERNS_LEFT]?: Record<number, EffectLayer["selection"]>;
}

export function cloneAdvancedContent(
  content: AdvancedContent,
): AdvancedContent {
  return {
    ...content,
    ...(content.template ? { template: structuredClone(content.template) } : {}),
    layers: content.layers.map(cloneLayer),
  };
}

export function cloneLayeredSceneContent(
  content: LayeredSceneContent,
): LayeredSceneContent {
  return {
    ...content,
    template: { ...content.template },
    layers: cloneAdvancedContent({
      kind: "layered",
      layers: content.layers,
    }).layers,
  };
}

export function cloneLayer(layer: EffectLayer): EffectLayer {
  const clone: EffectLayerWithAppliedAreaSegments = {
    ...layer,
    area: { ...layer.area },
    selection: { ...layer.selection },
    brightness_patterns: layer.brightness_patterns.map((pattern) => ({
      ...pattern,
    })),
    distribution: { ...layer.distribution },
    palette: clonePalette(layer.palette),
    selected_movement: { ...layer.selected_movement },
    overall_movement: { ...layer.overall_movement },
  };
  const appliedAreaSegments = (
    layer as EffectLayerWithAppliedAreaSegments
  )[APPLIED_AREA_SEGMENTS];
  if (appliedAreaSegments) {
    Object.defineProperty(clone, APPLIED_AREA_SEGMENTS, {
      value: { ...appliedAreaSegments },
      configurable: true,
    });
  }
  const layerLabel = (layer as EffectLayerWithAppliedAreaSegments)[LAYER_LABEL];
  if (layerLabel !== undefined) {
    setLayerLabel(clone, layerLabel);
  }
  const left = (layer as EffectLayerWithAppliedAreaSegments)[PATTERNS_LEFT];
  if (left) {
    Object.defineProperty(clone, PATTERNS_LEFT, { value: left, configurable: true });
  }
  return clone;
}

export function advancedLayerLabels(content: AdvancedContent): number[] {
  const labels = content.layers.map(
    (layer, index) =>
      (layer as EffectLayerWithAppliedAreaSegments)[LAYER_LABEL] ?? index + 1,
  );
  return validLayerLabels(labels, content.layers.length)
    ? labels
    : content.layers.map((_layer, index) => index + 1);
}

export function installAdvancedLayerLabels(
  content: AdvancedContent,
  labels: unknown,
): void {
  const resolved =
    Array.isArray(labels) && validLayerLabels(labels, content.layers.length)
      ? labels
      : content.layers.map((_layer, index) => index + 1);
  content.layers.forEach((layer, index) =>
    setLayerLabel(layer, resolved[index]),
  );
}

export function setAdvancedLayerLabel(
  layer: EffectLayer,
  label: number,
): void {
  setLayerLabel(layer, label);
}

export function nextAdvancedLayerLabel(content: AdvancedContent): number {
  const used = new Set(advancedLayerLabels(content));
  let candidate = 1;
  while (used.has(candidate)) {
    candidate += 1;
  }
  return candidate;
}

function setLayerLabel(layer: EffectLayer, label: number): void {
  Object.defineProperty(layer, LAYER_LABEL, {
    value: label,
    configurable: true,
    writable: true,
  });
}

function validLayerLabels(
  labels: readonly unknown[],
  layerCount: number,
): labels is number[] {
  return (
    labels.length === layerCount &&
    labels.every(
      (label) =>
        Number.isInteger(label) &&
        typeof label === "number" &&
        label > 0 &&
        label <= 255,
    ) &&
    new Set(labels).size === labels.length
  );
}

type Selection = EffectLayer["selection"];
type SelectionKey = Exclude<FillParameter["key"], "distance">;

function selectionValue(selection: Selection, key: SelectionKey): number {
  return key === "quantity" ? selectionQuantity(selection) : selection[key];
}

function withSelectionValue(selection: Selection, key: SelectionKey, value: number): Selection {
  return { ...selection, ...(key === "quantity" ? withSelectionQuantity(value) : { [key]: value }) };
}

/** The most a count may be in a layer's applied area, which a lamp's editor counts in whole tenths. */
function fillMaximum(parameter: FillParameter, layer: EffectLayer, lights: number | null): number {
  if (parameter.share === null || lights === null) return parameter.at_most;
  const width = layer.area.width_tenths || 10;
  const area = width === 10 ? lights : Math.floor(lights / 10) * width;
  return Math.min(parameter.at_most, Math.max(0, Math.floor(area / parameter.share) - parameter.less));
}

export function fillBounds(
  parameter: FillParameter,
  layer: EffectLayer,
  lights: number | null,
): { minimum: number; maximum: number } {
  const other = (key: string) => selectionValue(layer.selection, key as SelectionKey);
  const most = fillMaximum(parameter, layer, lights);
  const maximum = parameter.not_above ? Math.min(most, other(parameter.not_above)) : most;
  const minimum = parameter.not_below ? Math.max(parameter.minimum, other(parameter.not_below)) : parameter.minimum;
  return { minimum: Math.min(minimum, maximum), maximum };
}

/** As the reference does on an area change, the distance within the area is lowered to what the area holds. */
export function clampDistance(layer: EffectLayer, distance: FillParameter, lights: number | null): EffectLayer["selected_movement"] {
  const { maximum } = fillBounds(distance, layer, lights);
  return { ...layer.selected_movement, distance: Math.min(layer.selected_movement.distance, maximum) };
}

/** Lowers counts its area cannot hold.  A count is never raised. */
export function clampFillPattern(
  layer: EffectLayer,
  patterns: readonly FillPattern[],
  lights: number | null,
): Selection {
  const parameters = patterns.find((pattern) => pattern.type === layer.selection.type)?.parameters ?? [];
  const held = parameters.reduce((selection, parameter) => withSelectionValue(
    selection,
    parameter.key as SelectionKey,
    Math.min(selectionValue(selection, parameter.key as SelectionKey), fillMaximum(parameter, layer, lights)),
  ), layer.selection);
  return parameters.reduce((selection, { key, not_above }) => not_above
    ? withSelectionValue(selection, key as SelectionKey, Math.min(selectionValue(selection, key as SelectionKey), selectionValue(selection, not_above as SelectionKey)))
    : selection, held);
}

/** Each pattern keeps the values a layer last gave it; a new one takes the lamp's starts. */
export function chooseFillPattern(layer: EffectLayer, pattern: FillPattern, lights: number | null): EffectLayer {
  const clone: EffectLayerWithAppliedAreaSegments = cloneLayer(layer);
  const left = { ...clone[PATTERNS_LEFT], [layer.selection.type]: { ...layer.selection } };
  clone.selection = left[pattern.type] ?? pattern.parameters.reduce<Selection>(
    (selection, parameter) => withSelectionValue(selection, parameter.key as SelectionKey, parameter.start ?? fillMaximum(parameter, layer, lights)),
    { type: pattern.type, param_1: 0, param_2: 0 },
  );
  clone.selection = clampFillPattern(clone, [pattern], lights);
  Object.defineProperty(clone, PATTERNS_LEFT, { value: left, configurable: true });
  return clone;
}

export function selectionQuantity(selection: EffectLayer["selection"]): number {
  return selection.param_1 * 256 + selection.param_2;
}

export function withSelectionQuantity(quantity: number): Pick<EffectLayer["selection"], "param_1" | "param_2"> {
  const value = clampInteger(quantity, 0, 65535);
  return { param_1: Math.floor(value / 256), param_2: value % 256 };
}

export function layerBrightnessType(layer: EffectLayer): number {
  return layer.unknown_type_low + (layer.brightness_gradient ? 2 : 0);
}

/** Which of the lamp's two brightness types the layer holds; null when it holds neither. */
export function layerBrightnessChoice(layer: EffectLayer): number | null {
  return layer.unknown_type_low ? null : Number(layer.brightness_gradient);
}

export function withLayerBrightnessType(gradient: boolean): Partial<EffectLayer> {
  return { brightness_gradient: gradient, unknown_type_low: 0 };
}

interface AppliedAreaBounds {
  start: number;
  end: number;
}

interface AppliedAreaSegments extends AppliedAreaBounds {
  length: number;
}

export function adjustAppliedAreaLeftEdge(
  end: number,
  nextStart: number,
  maximum: number,
): AppliedAreaBounds {
  const boundedEnd = clampInteger(
    end,
    1,
    Math.max(1, Math.round(maximum)),
  );
  return {
    start: clampInteger(nextStart, 0, boundedEnd - 1),
    end: boundedEnd,
  };
}

export function adjustAppliedAreaRightEdge(
  start: number,
  nextEnd: number,
  maximum: number,
): AppliedAreaBounds {
  const boundedMaximum = Math.max(1, Math.round(maximum));
  const boundedStart = clampInteger(start, 0, boundedMaximum - 1);
  return {
    start: boundedStart,
    end: clampInteger(nextEnd, boundedStart + 1, boundedMaximum),
  };
}

export function moveAppliedArea(
  start: number,
  end: number,
  nextStart: number,
  maximum: number,
): AppliedAreaBounds {
  const boundedMaximum = Math.max(1, Math.round(maximum));
  const currentStart = clampInteger(start, 0, boundedMaximum - 1);
  const currentEnd = clampInteger(
    end,
    currentStart + 1,
    boundedMaximum,
  );
  const width = currentEnd - currentStart;
  const boundedStart = clampInteger(
    nextStart,
    0,
    boundedMaximum - width,
  );
  return {
    start: boundedStart,
    end: boundedStart + width,
  };
}

export function appliedAreaSegments(
  start: number,
  width: number,
  segmentCount: number,
): AppliedAreaSegments {
  const boundedSegmentCount = Math.max(1, Math.round(segmentCount));
  const effectiveWidth = appliedAreaEffectiveWidth(width);
  const startSegment = Math.min(
    boundedSegmentCount - 1,
    Math.floor(
      (clampInteger(start, 0, 9) * boundedSegmentCount) / 10,
    ),
  );
  const length = Math.max(
    1,
    Math.round(
      (clampInteger(
        effectiveWidth,
        1,
        10 - clampInteger(start, 0, 9),
      ) *
        boundedSegmentCount) /
        10,
    ),
  );
  const endSegment = Math.min(boundedSegmentCount, startSegment + length);
  return {
    start: startSegment,
    end: endSegment,
    length: endSegment - startSegment,
  };
}

export function appliedAreaEffectiveWidth(width: number): number {
  return width === 0 ? 10 : width;
}

export function appliedAreaWireBounds(
  start: number,
  end: number,
  segmentCount: number,
): AppliedAreaBounds {
  const boundedSegmentCount = Math.max(1, Math.round(segmentCount));
  const boundedStart = clampInteger(
    start,
    0,
    boundedSegmentCount - 1,
  );
  const boundedEnd = clampInteger(
    end,
    boundedStart + 1,
    boundedSegmentCount,
  );
  const wireStart = clampInteger(
    (boundedStart * 10) / boundedSegmentCount,
    0,
    9,
  );
  return {
    start: wireStart,
    end: clampInteger(
      (boundedEnd * 10) / boundedSegmentCount,
      wireStart + 1,
      10,
    ),
  };
}

export function layerAppliedAreaSegments(
  layer: EffectLayer,
  segmentCount: number,
): AppliedAreaSegments {
  const appliedAreaSegments = (
    layer as EffectLayerWithAppliedAreaSegments
  )[APPLIED_AREA_SEGMENTS];
  if (
    appliedAreaSegments?.segmentCount === segmentCount &&
    appliedAreaSegments.start >= 0 &&
    appliedAreaSegments.end <= segmentCount &&
    appliedAreaSegments.end > appliedAreaSegments.start
  ) {
    const wire = appliedAreaWireBounds(
      appliedAreaSegments.start,
      appliedAreaSegments.end,
      segmentCount,
    );
    if (
      layer.area.start_tenths === wire.start &&
      layer.area.width_tenths === wire.end - wire.start
    ) {
      return {
        start: appliedAreaSegments.start,
        end: appliedAreaSegments.end,
        length: appliedAreaSegments.end - appliedAreaSegments.start,
      };
    }
  }
  return appliedAreaSegmentsFromWire(layer, segmentCount);
}

export function withAppliedAreaSegments(
  layer: EffectLayer,
  start: number,
  end: number,
  segmentCount: number,
): EffectLayer {
  const boundedSegmentCount = Math.max(1, Math.round(segmentCount));
  const boundedStart = clampInteger(
    start,
    0,
    boundedSegmentCount - 1,
  );
  const boundedEnd = clampInteger(
    end,
    boundedStart + 1,
    boundedSegmentCount,
  );
  const wire = appliedAreaWireBounds(
    boundedStart,
    boundedEnd,
    boundedSegmentCount,
  );
  const clone = cloneLayer({
    ...layer,
    area: {
      start_tenths: wire.start,
      width_tenths: wire.end - wire.start,
    },
  }) as EffectLayerWithAppliedAreaSegments;
  Object.defineProperty(clone, APPLIED_AREA_SEGMENTS, {
    value: {
      segmentCount: boundedSegmentCount,
      start: boundedStart,
      end: boundedEnd,
    },
    configurable: true,
  });
  return clone;
}

function appliedAreaSegmentsFromWire(
  layer: EffectLayer,
  segmentCount: number,
): AppliedAreaSegments {
  return appliedAreaSegments(
    layer.area.start_tenths,
    layer.area.width_tenths,
    segmentCount,
  );
}

export const priorityOptions = (layers: number): { value: number; label: string; ariaLabel?: string }[] => [
  { value: 0, label: "-", ariaLabel: "No priority" },
  ...Array.from({ length: layers }, (_, index) => ({ value: index + 1, label: String(index + 1) })),
];
