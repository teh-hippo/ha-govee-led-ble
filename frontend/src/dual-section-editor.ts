import { html, nothing } from "lit";
import type { LivePreviewInteraction } from "./live-preview-controller";
import type { SliderControlChange } from "./slider-control";
import type { ColourSection, DualSectionContent, DualSectionPreset, RGB } from "./types";

type Change = (value: DualSectionContent, interaction?: LivePreviewInteraction) => void;

export function renderDualSections(
  content: DualSectionContent, presets: DualSectionPreset[], disabled: boolean, change: Change, startId: string | undefined,
) {
  const second = presets.find(preset => preset.content.second)?.content.second;
  if (!second) return nothing;
  const both = presets.find(preset => preset.content.first && preset.content.second);
  const start = presets.find(preset => preset.id === startId)!;

  function editor(key: "first" | "second", label: string) {
    const layer = content[key];
    const options = presets.filter(preset => preset !== both && preset.content[key] !== null);
    const selected = options.find(({ content: candidate }) => {
      const option = candidate[key];
      return layer && option && option.effect === layer.effect && option.flag === layer.flag &&
        (option.kelvin || option.parameter === layer.parameter);
    });
    const other = key === "first" ? content.second : content.first;
    function update(fields: Partial<ColourSection>, interaction?: LivePreviewInteraction) {
      if (layer) change({ ...content, [key]: { ...layer, ...fields } }, interaction);
    }
    function slider(field: "speed" | "parameter" | "kelvin", title: string, minimum: number, maximum: number) {
      return html`<govee-slider-control .label=${title} .value=${layer?.[field]} .minimum=${minimum}
        .maximum=${maximum} .disabled=${disabled}
        @value-changed=${({ detail }: CustomEvent<SliderControlChange>) => update({ [field]: detail.value }, detail.interaction)}
      ></govee-slider-control>`;
    }
    return html`<section class="parameter-group">
      <label class="field"><span>${label}</span>
        <select ?disabled=${disabled} @change=${(event: Event) => {
          const id = (event.target as HTMLSelectElement).value;
          const choice = options.find(option => option.id === id);
          change({ ...content, [key]: choice ? structuredClone(choice.content[key]) : null });
        }}>
          ${other ? html`<option value="" ?selected=${!layer}>Off</option>` : nothing}
          ${options.map(option => html`<option value=${option.id} ?selected=${selected === option}>${option.label}</option>`)}
        </select>
      </label>
      ${layer ? html`
        ${slider("speed", "Speed", ...(selected ?? start).speed)}
        ${layer.kelvin ? html`
          ${slider("kelvin", "Colour temperature (K)", ...(selected ?? start).kelvin)}
          ${slider("parameter", "Brightness", ...(selected ?? start).brightness)}
        ` : html`
          <govee-palette-editor .palette=${layer.palette} .minColours=${(selected ?? start).palette[0]} .maxColours=${(selected ?? start).palette[1]} .disabled=${disabled}
            @palette-changed=${({ detail }: CustomEvent<{ palette: RGB[]; interaction: LivePreviewInteraction }>) =>
              update({ palette: detail.palette }, detail.interaction)}
          ></govee-palette-editor>
          ${layer.background ? html`<govee-single-colour-field label="Background" .colour=${layer.background}
            .disabled=${disabled} @colour-changed=${({ detail }: CustomEvent<{ colour: RGB }>) => update({ background: detail.colour })}
          ></govee-single-colour-field>` : nothing}
        `}
      ` : nothing}
    </section>`;
  }

  return html`<section class="editor">
    <label class="field"><span>Layout</span>
      <select ?disabled=${disabled} @change=${(event: Event) => {
        const basic = (event.target as HTMLSelectElement).value === "basic";
        change({ ...content, basic, first: basic ? null : content.first ?? structuredClone(both?.content.first ?? null), second: content.second ?? structuredClone(second) });
      }}>
        <option value="basic" ?selected=${content.basic}>Basic (shared colours)</option>
        <option value="advanced" ?selected=${!content.basic}>Advanced (independent sections)</option>
      </select>
    </label>
    ${content.basic ? nothing : editor("first", "Section 1")}
    ${editor("second", content.basic ? "Effect" : "Section 2")}
  </section>`;
}
