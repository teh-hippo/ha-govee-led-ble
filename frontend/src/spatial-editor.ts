import { html, nothing } from "lit";
import type { LivePreviewInteraction } from "./live-preview-controller";
import type { SliderControlChange } from "./slider-control";
import type { RGB, SpatialContent, SpatialControls } from "./types";

type Change = (content: SpatialContent, interaction?: LivePreviewInteraction) => void;

type Directional = Extract<SpatialContent, { direction: string }>;

function directionOptions(content: SpatialContent, defaults: SpatialContent[]): Directional[] {
  const options = new Map<string, Directional>();
  for (const preset of defaults) {
    if (preset.motion === content.motion && "direction" in preset && !options.has(preset.direction)) {
      options.set(preset.direction, preset);
    }
  }
  return [...options.values()];
}

function selectSpatialDirection(content: SpatialContent, preset: Directional): SpatialContent {
  const next = { ...preset, speed: content.speed, palette: content.palette };
  if ("rebound" in next && "rebound" in content) next.rebound = content.rebound;
  if (next.motion === "scanning" && content.motion === "scanning") next.angle = content.angle;
  if ("colourful" in next && "colourful" in content) {
    next.colourful = content.colourful;
    next.count = content.count;
  }
  return next;
}

export function renderSpatial(content: SpatialContent, defaults: SpatialContent[], disabled: boolean, change: Change, controls?: SpatialControls) {
  const directions = "direction" in content ? directionOptions(content, defaults) : [];
  const countLabel = content.motion === "flow" ? "Points" : content.motion === "breathe" ? "Lights" : "Laps";
  const canSynchronise = "synchronised" in content &&
    defaults.some(option => "synchronised" in option && option.synchronised !== content.synchronised);
  const labels = { direction: "Direction", shape: "Shape", width: "Width", cube: "Cube size",
    count: content.motion === "snake" ? "Snakes" : "Balls" };
  const slider = (label: string, value: number, minimum: number, maximum: number, update: (value: number) => SpatialContent, step = 1) =>
    html`<govee-slider-control .label=${label} .value=${value} .valueText=${String(value)}
      .minimum=${minimum} .maximum=${maximum} .step=${step} .disabled=${disabled}
      @value-changed=${({ detail }: CustomEvent<SliderControlChange>) => change(update(detail.value), detail.interaction)}
    ></govee-slider-control>`;
  const toggle = (label: string, checked: boolean, update: (value: boolean) => SpatialContent) =>
    html`<label><input type="checkbox" .checked=${checked} ?disabled=${disabled}
      @change=${(event: Event) => change(update((event.target as HTMLInputElement).checked))}>${label}</label>`;
  return html`<div class="parameter-stack">
    <div class="parameter-group">
      <span class="parameter-label">Colours</span>
      <govee-palette-editor .palette=${content.palette} .minColours=${controls?.palette_min ?? 1} .maxColours=${8} .disabled=${disabled}
        @palette-changed=${({ detail }: CustomEvent<{ palette: RGB[]; interaction: LivePreviewInteraction }>) =>
          change({ ...content, palette: detail.palette }, detail.interaction)}
      ></govee-palette-editor>
    </div>
    ${"background" in content ? html`<govee-single-colour-field label="Background" .colour=${content.background}
      .disabled=${disabled} @colour-changed=${({ detail }: CustomEvent<{ colour: RGB; interaction?: LivePreviewInteraction }>) =>
        change({ ...content, background: detail.colour }, detail.interaction)}
    ></govee-single-colour-field>` : nothing}
    ${slider("Speed", content.speed, controls?.speed_min ?? 0, 100, speed => ({ ...content, speed }))}
    ${controls ? Object.entries(controls.options).map(([key, values]) => html`
      <label class="field"><span>${labels[key as keyof typeof labels]}</span>
        <select ?disabled=${disabled} @change=${(event: Event) => {
          const value = values[(event.target as HTMLSelectElement).selectedIndex];
          if (value !== undefined) change({ ...content, [key]: value });
        }}>
          ${values.map(value => html`<option .selected=${value === Reflect.get(content, key)} value=${value}>
            ${typeof value === "string" ? value[0].toUpperCase() + value.slice(1) : value}</option>`)}
        </select>
      </label>`) : nothing}
    ${"trail" in content ? toggle("Trail", content.trail, trail => ({ ...content, trail })) : nothing}
    ${!controls && "direction" in content ? html`<label class="field"><span>Direction</span>
      <select ?disabled=${disabled} @change=${(event: Event) => {
        const option = directions[(event.target as HTMLSelectElement).selectedIndex];
        if (option) change(selectSpatialDirection(content, option));
      }}>
        ${directions.map(option => html`<option .selected=${option.direction === content.direction}
          value=${option.direction}>${option.direction.startsWith("line_") ? `Flow ${option.direction.slice(5)}` :
            option.direction[0].toUpperCase() + option.direction.slice(1)}</option>`)}
      </select></label>` : nothing}
    ${content.motion === "scanning" ? slider("Angle (°)", content.angle, 30, 360, angle => ({ ...content, angle }), 30) : nothing}
    ${content.motion === "gradient_block" ? html`
      ${slider("Minimum blocks", content.block_min, 1, content.count, block_min => ({ ...content, block_min }))}
      ${slider("Maximum blocks", content.count, content.block_min, 12, count => ({ ...content, count }))}
    ` : !controls && "count" in content ? slider(countLabel, content.count, 1, content.motion === "breathe" ? 30 : 5, count => ({ ...content, count })) : nothing}
    ${"rebound" in content ? toggle("Rebound", content.rebound, rebound => ({ ...content, rebound })) : nothing}
    ${"colourful" in content ? toggle("Colourful", content.colourful, colourful => ({ ...content, colourful })) : nothing}
    ${canSynchronise ? toggle("Synchronised", content.synchronised, synchronised => ({ ...content, synchronised })) : nothing}
  </div>`;
}
