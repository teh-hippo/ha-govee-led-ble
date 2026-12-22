import { html, nothing } from "lit";
import { renderDrawing } from "./drawing-editor";
import { blankCustomEffect } from "./effect-editor-model";
import type { LivePreviewInteraction } from "./live-preview-controller";
import type { DeviceCatalogue, GroupedContent, PaletteContent } from "./types";

type Group = GroupedContent["groups"][number];

export function renderBulbGroups(
  content: GroupedContent, catalogue: DeviceCatalogue, disabled: boolean,
  change: (value: GroupedContent, interaction?: LivePreviewInteraction) => void,
) {
  const bulbs = Array.from({ length: catalogue.grouped_positions ?? 0 }, (_, i) => i + 1);
  const free = bulbs.find(bulb => !content.groups.some(group => group.bulbs.includes(bulb)));
  const install = (groups: Group[], interaction?: LivePreviewInteraction) => change({ kind: "grouped", groups }, interaction);
  return html`
    ${content.groups.map((group, index) => {
      const update = (patch: Partial<Group>, interaction?: LivePreviewInteraction) =>
        install(content.groups.map(item => item === group ? { ...item, ...patch } : item), interaction);
      const child = group.child;
      return html`<fieldset class="card" ?disabled=${disabled}>
        <legend>Group ${index + 1}</legend>
        <div class="actions">
          ${bulbs.map(bulb => html`<button type="button" aria-pressed=${group.bulbs.includes(bulb)}
            ?disabled=${group.bulbs.length === 1 && group.bulbs.includes(bulb)}
            @click=${() => {
              const remove = group.bulbs.includes(bulb);
              install(content.groups.map(item => ({
                ...item, bulbs: item === group && !remove ? [...item.bulbs, bulb] : item.bulbs.filter(n => n !== bulb),
              })).filter(item => item.bulbs.length));
            }}>${bulb}</button>`)}
        </div>
        <label>Effect
          <select @change=${(event: Event) => {
            const value = (event.target as HTMLSelectElement).value;
            const next = value === "drawing" ? blankCustomEffect("drawing", catalogue) : blankCustomEffect("palette", catalogue, Number(value));
            if (next.kind === "palette" || next.kind === "drawing") update({ child: next });
          }}>
            ${catalogue.palette?.effects.filter(effect => effect.grouped !== false).map(effect => html`<option value=${effect.family}
              .selected=${child.kind === "palette" && child.family === effect.family}>${effect.label}</option>`)}
            ${catalogue.drawing ? html`<option value="drawing" .selected=${child.kind === "drawing"}>Drawing</option>` : nothing}
          </select>
        </label>
        ${child.kind === "palette" ? html`<govee-custom-effect-editor .content=${child} .catalogue=${catalogue} .disabled=${disabled}
          @content-changed=${(event: CustomEvent<{ content: PaletteContent; interaction?: LivePreviewInteraction }>) =>
            update({ child: event.detail.content }, event.detail.interaction)}></govee-custom-effect-editor>`
          : catalogue.drawing ? renderDrawing(child, catalogue.drawing, disabled, value => update({ child: value }))
            : html`<p>Drawing is unavailable on this controller.</p>`}
        <button type="button" ?disabled=${content.groups.length === 1}
          @click=${() => install(content.groups.filter(item => item !== group))}>Remove group</button>
      </fieldset>`;
    })}
    <button type="button" ?disabled=${disabled || free === undefined} @click=${() => {
      const child = blankCustomEffect("palette", catalogue);
      if (free !== undefined && child.kind === "palette") install([...content.groups, { bulbs: [free], child }]);
    }}>Add group</button>
  `;
}
