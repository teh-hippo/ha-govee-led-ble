import { html, nothing } from "lit";
import type { SegmentedControlChange, SegmentedControlOption } from "./segmented-control";
import "./segmented-control";
import type { DeviceCatalogue, SceneGroup, SceneGroupsCatalogue, SceneGroupsContent, SceneRef } from "./types";

const lightsText = (lights: number) => `${lights} ${lights === 1 ? "light" : "lights"}`;

export function sceneGroupsCatalogue(catalogue: DeviceCatalogue | undefined): SceneGroupsCatalogue | undefined {
  const spec = catalogue?.scene_groups;
  return catalogue?.custom_kinds.includes("scene_groups") && spec?.groups.length && spec.scenes.length ? spec : undefined;
}

export function sceneGroupDraftError(content: SceneGroupsContent, spec: SceneGroupsCatalogue | undefined): string | undefined {
  if (!spec) return "Scene groups are unavailable on this light.";
  if (content.assignments.length !== spec.groups.length) return "This effect was made for a different number of scene groups.";
  if (content.assignments.includes(null)) return "Choose a scene for every group.";
  if (content.assignments.some(ref => !spec.scenes.some(scene => sameScene(ref, scene)))) {
    return "Replace any scenes that are unavailable on this light.";
  }
  return undefined;
}

/** Keep each existing group's scene and leave added groups unassigned, so an effect can follow a new layout. */
export function fitSceneGroups(content: SceneGroupsContent, spec: SceneGroupsCatalogue): SceneGroupsContent {
  if (content.assignments.length === spec.groups.length) return content;
  return { ...content, assignments: spec.groups.map((_group, index) => content.assignments[index] ?? null) };
}

function sameScene(left: SceneRef | null | undefined, right: SceneRef): boolean {
  return left?.scene_id === right.scene_id && left.effect_id === right.effect_id;
}

export function renderSceneGroups(
  content: SceneGroupsContent, spec: SceneGroupsCatalogue, disabled: boolean, change: (content: SceneGroupsContent) => void,
) {
  return html`<section class="card">
    <h3 class="section-title">Scenes by group</h3>
    ${spec.groups.map(({ lights, reversed }, index) => {
      const current = content.assignments[index];
      const selected = spec.scenes.findIndex(scene => sameScene(current, scene));
      return html`<label class="field">
        <span>Group ${index + 1} (${lightsText(lights)}${reversed ? `, ${spec.directions[1].toLowerCase()}` : ""})</span>
        <select ?disabled=${disabled} @change=${(event: Event) => {
          const scene = spec.scenes[Number((event.target as HTMLSelectElement).value)];
          if (!scene) return;
          const { scene_id, effect_id } = scene;
          change({ ...content, assignments: content.assignments.map((ref, n) => n === index ? { scene_id, effect_id } : ref) });
        }}>
          <option value="-1" disabled .selected=${selected < 0}>${current ? "Scene unavailable" : "Choose a scene"}</option>
          ${spec.scenes.map((scene, n) => html`<option value=${n} .selected=${n === selected}>${scene.name}</option>`)}
        </select>
      </label>`;
    })}
  </section>`;
}

function sameLayout(left: readonly SceneGroup[], right: readonly SceneGroup[]): boolean {
  return left.length === right.length &&
    left.every((group, index) => group.lights === right[index]?.lights && group.reversed === right[index]?.reversed);
}

export function splitSceneGroup(groups: readonly SceneGroup[], index: number, spec: SceneGroupsCatalogue): SceneGroup[] | undefined {
  const group = groups[index];
  if (!group || groups.length >= spec.layout.max_groups || group.lights < spec.layout.min_lights_to_split) return undefined;
  const first = Math.floor(group.lights / 2);
  return [...groups.slice(0, index), { ...group, lights: first }, { ...group, lights: group.lights - first }, ...groups.slice(index + 1)];
}

function mergeSceneGroup(groups: readonly SceneGroup[], index: number): SceneGroup[] | undefined {
  const group = groups[index];
  const next = groups[index + 1];
  if (!group || !next) return undefined;
  return [...groups.slice(0, index), { ...group, lights: group.lights + next.lights }, ...groups.slice(index + 2)];
}

/** Resize one group by moving its boundary with the following group, or the previous one for the last group. */
export function resizeSceneGroup(
  groups: readonly SceneGroup[], index: number, lights: number, spec: SceneGroupsCatalogue,
): SceneGroup[] | undefined {
  const neighbour = index < groups.length - 1 ? index + 1 : index - 1;
  const group = groups[index];
  const other = groups[neighbour];
  if (!group || !other || !Number.isInteger(lights)) return undefined;
  const remaining = other.lights - (lights - group.lights);
  if (lights < spec.layout.min_group_lights || remaining < spec.layout.min_group_lights) return undefined;
  return groups.map((each, n) => n === index ? { ...each, lights } : n === neighbour ? { ...each, lights: remaining } : each);
}

export function sceneGroupLayoutError(groups: readonly SceneGroup[], spec: SceneGroupsCatalogue): string | undefined {
  const { max_groups: max, min_group_lights: min } = spec.layout;
  if (groups.length < 1 || groups.length > max) return `Use between 1 and ${max} scene groups.`;
  if (groups.some(group => !Number.isInteger(group.lights) || group.lights < min)) return `Each scene group needs at least ${lightsText(min)}.`;
  const total = spec.groups.reduce((sum, group) => sum + group.lights, 0);
  if (groups.reduce((sum, group) => sum + group.lights, 0) !== total) return `Scene groups must cover all ${lightsText(total)}.`;
  return undefined;
}

export interface SceneGroupLayoutEditor {
  /** The layout the edit started from; the light refuses the save if it no longer reports this. */
  base: SceneGroup[] | undefined;
  draft: SceneGroup[] | undefined;
  disabled: boolean;
  change: (draft: SceneGroup[] | undefined) => void;
  save: (expected: SceneGroup[], groups: SceneGroup[]) => void;
}

const directions = ({ directions: [forward, reversed] }: SceneGroupsCatalogue): readonly SegmentedControlOption<boolean>[] => [
  { value: false, label: forward },
  { value: true, label: reversed },
];

export function renderSceneGroupLayout(spec: SceneGroupsCatalogue, editor: SceneGroupLayoutEditor) {
  const { base, draft, disabled, change } = editor;
  if (!draft || !base) {
    return html`<section class="card scene-group-layout">
      <h3 class="section-title">Scene-group layout</h3>
      <p class="muted">Saved on the light. Scene group effects choose what plays on these groups.</p>
      <ol class="scene-group-summary">
        ${spec.groups.map(group => html`<li>${lightsText(group.lights)}, ${spec.directions[Number(group.reversed)].toLowerCase()}</li>`)}
      </ol>
      <div class="actions">
        <button class="secondary" type="button" ?disabled=${disabled}
          @click=${() => change(spec.groups.map(group => ({ ...group })))}>Edit scene-group layout</button>
      </div>
    </section>`;
  }
  const error = sameLayout(base, spec.groups)
    ? sceneGroupLayoutError(draft, spec)
    : "The light's layout changed while you were editing. Cancel and edit it again.";
  const unchanged = sameLayout(draft, base);
  return html`<section class="card scene-group-layout">
    <h3 class="section-title">Edit scene-group layout</h3>
    <p class="muted">Saving changes the groups on the light. Saved scene group effects made for a different number of groups will need new scenes.</p>
    <div class="parameter-stack">
      ${draft.map((group, index) => html`<div class="scene-group-row">
        <label class="field">
          <span>Group ${index + 1} lights</span>
          <input type="number" min=${spec.layout.min_group_lights} step="1" .value=${String(group.lights)}
            ?disabled=${disabled || draft.length === 1}
            @change=${(event: Event) => {
              const input = event.target as HTMLInputElement;
              const next = resizeSceneGroup(draft, index, Number(input.value), spec);
              if (next) change(next);
              else input.value = String(group.lights);
            }}>
        </label>
        <govee-segmented-control .label=${`Group ${index + 1} direction`} .value=${group.reversed} .options=${directions(spec)}
          .disabled=${disabled}
          @value-changed=${({ detail }: CustomEvent<SegmentedControlChange<boolean>>) =>
            change(draft.map((each, n) => n === index ? { ...each, reversed: detail.value } : each))}
        ></govee-segmented-control>
        <div class="scene-group-row-actions">
          <button class="secondary" type="button" ?disabled=${disabled || !splitSceneGroup(draft, index, spec)}
            @click=${() => { const next = splitSceneGroup(draft, index, spec); if (next) change(next); }}>Split</button>
          <button class="secondary" type="button" ?disabled=${disabled || index === draft.length - 1}
            @click=${() => { const next = mergeSceneGroup(draft, index); if (next) change(next); }}>Merge with next</button>
        </div>
      </div>`)}
    </div>
    ${error ? html`<p class="scene-group-error" role="alert">${error}</p>` : nothing}
    <div class="actions">
      <button class="secondary" type="button" ?disabled=${disabled} @click=${() => change(undefined)}>Cancel</button>
      <button class="primary" type="button" ?disabled=${disabled || error !== undefined || unchanged}
        @click=${() => editor.save(base, draft)}>Save layout to light</button>
    </div>
  </section>`;
}
