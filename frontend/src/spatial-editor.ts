import { html, nothing } from "lit";
import type { LivePreviewInteraction } from "./live-preview-controller";
import type { SliderControlChange } from "./slider-control";
import type { RGB, SpatialContent, SpatialControls } from "./types";

type Change = (content: SpatialContent, interaction?: LivePreviewInteraction) => void;

/** A choice whose preset has other fields brings them, keeping every value both share. */
export function chooseSpatial(content: SpatialContent, defaults: SpatialContent[], field: string, value: string | number): SpatialContent {
  const preset = defaults.find(item => item.motion === content.motion && item[field] === value);
  if (!preset) return { ...content, [field]: value };
  const kept = Object.entries(content).filter(([key]) => key in preset);
  return { ...preset, ...Object.fromEntries(kept), [field]: value } as SpatialContent;
}

export function renderSpatial(content: SpatialContent, defaults: SpatialContent[], disabled: boolean, change: Change, controls?: SpatialControls) {
  if (!controls) return nothing;
  const label = (key: string) => controls.labels[key] ?? key[0].toUpperCase() + key.slice(1).replaceAll("_", " ");
  const limit = (value: number | string, offset: number) => typeof value === "string" ? Number(content[value]) + offset : value;
  const slider = (name: string, field: string, minimum: number, maximum: number, step = 1) =>
    html`<govee-slider-control .label=${name} .value=${content[field]} .valueText=${String(content[field])}
      .minimum=${minimum} .maximum=${maximum} .step=${step} .disabled=${disabled}
      @value-changed=${({ detail }: CustomEvent<SliderControlChange>) => change({ ...content, [field]: detail.value }, detail.interaction)}
    ></govee-slider-control>`;
  return html`<div class="parameter-stack">
    <div class="parameter-group">
      <span class="parameter-label">Colours</span>
      <govee-palette-editor .palette=${content.palette} .minColours=${controls.palette[0]} .maxColours=${controls.palette[1]} .disabled=${disabled}
        @palette-changed=${({ detail }: CustomEvent<{ palette: RGB[]; interaction: LivePreviewInteraction }>) =>
          change({ ...content, palette: detail.palette }, detail.interaction)}
      ></govee-palette-editor>
    </div>
    ${"background" in content ? html`<govee-single-colour-field label="Background" .colour=${content.background}
      .disabled=${disabled} @colour-changed=${({ detail }: CustomEvent<{ colour: RGB; interaction?: LivePreviewInteraction }>) =>
        change({ ...content, background: detail.colour }, detail.interaction)}
    ></govee-single-colour-field>` : nothing}
    ${slider("Speed", "speed", ...controls.speed)}
    ${Object.entries(controls.options).map(([field, values]) => html`<label class="field"><span>${label(field)}</span>
      <select ?disabled=${disabled} @change=${(event: Event) => {
        const value = values[(event.target as HTMLSelectElement).selectedIndex];
        if (value !== undefined) change(chooseSpatial(content, defaults, field, value));
      }}>
        ${values.map(value => html`<option .selected=${value === content[field]} value=${value}>
          ${typeof value === "string" ? label(value) : value}</option>`)}
      </select></label>`)}
    ${Object.entries(controls.ranges).map(([field, range]) => field in content
      ? slider(label(field), field, limit(range.min, range.gap), limit(range.max, -range.gap), range.step) : nothing)}
    ${Object.entries(content).map(([field, value]) => typeof value === "boolean" ? html`<label>
      <input type="checkbox" .checked=${value} ?disabled=${disabled}
        @change=${(event: Event) => change({ ...content, [field]: (event.target as HTMLInputElement).checked })}>${label(field)}</label>` : nothing)}
  </div>`;
}
