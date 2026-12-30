import { html, nothing } from "lit";
import type { Limits, RGB } from "./types";

const starEffects = ["flicker", "movement"] as const;
type Layer = { enabled: boolean; brightness: number; pattern: string; speed: number; colours: RGB[] };
type Stars = { enabled: boolean; brightness: number; flicker: boolean; flicker_speed: number; movement: boolean; movement_speed: number };
type Aurora = { enabled: boolean; speed: number; direction: string; coarse: Layer; fine: Layer };
type Simple = { kind: "projection"; mode: "simple"; motion: string; layer: string; direction?: string; speed: number; colours: RGB[] };
export type ProjectionContent = Simple | { kind: "projection"; mode: "advanced"; stars: Stars; aurora: Aurora };
export interface ProjectionControls {
  patterns: string[]; directions: string[]; palette: Limits; speed: Limits; star_speed: Limits; level: Limits;
  /** The name of each motion and choice. */
  labels: Record<string, string>;
  /** The heading over each simple layer choice. */
  headings: Record<string, string>;
}

function check(valid: boolean): asserts valid {
  if (!valid) throw new Error("Malformed Effect Studio server payload: projection is invalid.");
}

function fields(value: unknown, keys: string[]): Record<string, unknown> {
  check(typeof value === "object" && value !== null && !Array.isArray(value));
  check(Object.keys(value).length === keys.length && keys.every(key => Object.hasOwn(value, key)));
  return value as Record<string, unknown>;
}

function integer(value: unknown, min = 0, max = 100) {
  check(typeof value === "number" && Number.isInteger(value) && value >= min && value <= max);
}

function text(value: unknown): asserts value is string {
  check(typeof value === "string");
}

export function decodeProjectionControls(value: unknown): ProjectionControls {
  const controls = fields(value, ["patterns", "directions", "palette", "speed", "star_speed", "level", "labels", "headings"]);
  for (const names of [controls.labels, controls.headings]) {
    check(typeof names === "object" && names !== null);
    Object.values(names).forEach(text);
  }
  for (const choices of [controls.patterns, controls.directions]) {
    check(Array.isArray(choices) && choices.length > 0);
    choices.forEach(text);
  }
  for (const range of [controls.palette, controls.speed, controls.star_speed, controls.level]) {
    check(Array.isArray(range) && range.length === 2);
    range.forEach(value => check(Number.isInteger(value)));
  }
  return structuredClone(controls) as unknown as ProjectionControls;
}

function palette(value: unknown) {
  check(Array.isArray(value) && value.length > 0);
  for (const colour of value) {
    check(Array.isArray(colour) && colour.length === 3);
    for (const channel of colour) integer(channel, 0, 255);
  }
}

export function decodeProjection(value: unknown): ProjectionContent {
  check(typeof value === "object" && value !== null && "kind" in value && value.kind === "projection" && "mode" in value);
  if (value.mode === "simple") {
    const keys = ["kind", "mode", "motion", "layer", "speed", "colours"];
    const directed = "direction" in value;
    const simple = fields(value, directed ? [...keys, "direction"] : keys);
    if (directed) text(simple.direction);
    text(simple.motion);
    text(simple.layer);
    integer(simple.speed);
    palette(simple.colours);
  } else {
    check(value.mode === "advanced");
    const advanced = fields(value, ["kind", "mode", "stars", "aurora"]);
    const stars = fields(advanced.stars, ["enabled", "brightness", "flicker", "flicker_speed", "movement", "movement_speed"]);
    check(typeof stars.enabled === "boolean");
    integer(stars.brightness);
    for (const effect of starEffects) {
      check(typeof stars[effect] === "boolean");
      integer(stars[`${effect}_speed`]);
    }
    const aurora = fields(advanced.aurora, ["enabled", "speed", "direction", "coarse", "fine"]);
    check(typeof aurora.enabled === "boolean");
    integer(aurora.speed);
    text(aurora.direction);
    for (const key of ["coarse", "fine"]) {
      const layer = fields(aurora[key], ["enabled", "brightness", "pattern", "speed", "colours"]);
      check(typeof layer.enabled === "boolean");
      integer(layer.brightness);
      text(layer.pattern);
      integer(layer.speed);
      palette(layer.colours);
    }
  }
  const result = structuredClone(value) as ProjectionContent;
  if (result.mode === "advanced") {
    check(result.stars.enabled || result.aurora.enabled);
    check(!result.aurora.enabled || result.aurora.coarse.enabled || result.aurora.fine.enabled);
  }
  return result;
}

export function projectionLabel(content: ProjectionContent, controls: ProjectionControls): string {
  return content.mode === "advanced" ? controls.labels.advanced : `${controls.labels[content.motion]} · ${controls.labels[content.layer]}`;
}

export function renderProjection(content: ProjectionContent, defaults: ProjectionContent[], controls: ProjectionControls | undefined,
  disabled: boolean, change: (content: ProjectionContent) => void) {
  if (!controls) return nothing;
  const { patterns, directions, palette, speed: speeds, star_speed: starSpeeds, level, labels, headings } = controls;
  function slider(label: string, value: number, update: (value: number) => void, [minimum, maximum]: Limits = speeds) {
    return html`<govee-slider-control .label=${label} .value=${value} .minimum=${minimum} .maximum=${maximum} .disabled=${disabled}
      @value-changed=${({ detail }: CustomEvent<{ value: number }>) => update(detail.value)}
    ></govee-slider-control>`;
  }
  function options<T extends string>(label: string, values: readonly T[], value: T, update: (value: T) => void, locked = false,
    names: Record<string, string> = labels) {
    return html`<govee-segmented-control .label=${label} .value=${value} .disabled=${disabled || locked}
      .options=${values.map(item => ({ value: item, label: names[item] }))}
      @value-changed=${({ detail }: CustomEvent<{ value: T }>) => update(detail.value)}
    ></govee-segmented-control>`;
  }
  function colours(value: RGB[], update: (value: RGB[]) => void) {
    return html`<govee-palette-editor .palette=${value} .minColours=${palette[0]} .maxColours=${palette[1]} .disabled=${disabled}
      @palette-changed=${({ detail }: CustomEvent<{ palette: RGB[] }>) => update(detail.palette)}
    ></govee-palette-editor>`;
  }
  function enabled(label: string, value: boolean, update: (value: boolean) => void, required = false) {
    return options(label, ["off", "on"] as const, value ? "on" : "off", choice => update(choice === "on"), required && value, { off: "Off", on: "On" });
  }
  if (content.mode === "simple") {
    const layers = defaults.flatMap(item => item.mode === "simple" && item.motion === content.motion ? [item.layer] : []);
    return html`<section class="editor">
      ${options(headings[content.layer], layers, content.layer,
        layer => change({ ...content, layer }))}
      ${content.direction === undefined ? nothing
        : options(labels.direction, directions, content.direction, direction => change({ ...content, direction }))}
      ${slider("Speed", content.speed, speed => change({ ...content, speed }))}
      ${colours(content.colours, colours => change({ ...content, colours }))}
    </section>`;
  }

  const { stars, aurora } = content;
  const setStars = (patch: Partial<Stars>) => change({ ...content, stars: { ...stars, ...patch } });
  const setAurora = (patch: Partial<Aurora>) => change({ ...content, aurora: { ...aurora, ...patch } });
  function layer(key: "coarse" | "fine") {
    const part = aurora[key];
    const update = (patch: Partial<Layer>) => setAurora({ [key]: { ...part, ...patch } });
    return html`<section class="parameter-group">
      ${enabled(labels[key], part.enabled, enabled => update({ enabled }), !aurora[key === "fine" ? "coarse" : "fine"].enabled)}
      ${part.enabled ? html`
        ${slider(labels.brightness, part.brightness, brightness => update({ brightness }), level)}
        ${options(labels.pattern, patterns, part.pattern, pattern => update({ pattern }))}
        ${slider(labels.change_speed, part.speed, speed => update({ speed }))}
        ${colours(part.colours, colours => update({ colours }))}
      ` : nothing}
    </section>`;
  }
  return html`<section class="editor">
    <details name="projection-component" open>
      <summary class="parameter-label">${headings[starEffects[0]]}</summary>
      <section class="parameter-group">
        ${enabled(headings[starEffects[0]], stars.enabled, enabled => setStars({ enabled }), !aurora.enabled)}
        ${stars.enabled ? html`
          ${slider(labels.brightness, stars.brightness, brightness => setStars({ brightness }), level)}
          ${starEffects.map(effect => html`
            ${enabled(labels[effect], stars[effect], value => setStars({ [effect]: value }))}
            ${stars[effect] ? slider(`${labels[effect]} speed`, stars[`${effect}_speed`], speed => setStars({ [`${effect}_speed`]: speed }), starSpeeds) : nothing}
          `)}
        ` : nothing}
      </section>
    </details>
    <details name="projection-component">
      <summary class="parameter-label">${headings.coarse}</summary>
      <section class="parameter-group">
        ${enabled(headings.coarse, aurora.enabled, enabled => setAurora(enabled && !aurora.coarse.enabled && !aurora.fine.enabled
          ? { enabled, coarse: { ...aurora.coarse, enabled }, fine: { ...aurora.fine, enabled } } : { enabled }), !stars.enabled)}
        ${aurora.enabled ? html`
          ${slider(labels.flow_speed, aurora.speed, speed => setAurora({ speed }))}
          ${options(labels.direction, directions, aurora.direction, direction => setAurora({ direction }))}
          ${layer("coarse")}
          ${layer("fine")}
        ` : nothing}
      </section>
    </details>
  </section>`;
}
