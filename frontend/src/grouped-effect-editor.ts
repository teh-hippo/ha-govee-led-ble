import { css, html, nothing, svg } from "lit";
import { property, state } from "lit/decorators.js";
import { keyed } from "lit/directives/keyed.js";
import type { EffectStudioApi } from "./api";
import { bulbStringStyles, bulbStyles } from "./bulb-styles";
import "./custom-effect-editor";
import { renderDrawing } from "./drawing-editor";
import { editable, rowOffset } from "./drawing-model";
import { blankCustomEffect } from "./effect-editor-model";
import type { LivePreviewInteraction } from "./live-preview-controller";
import { fillActions, PaintedStrip } from "./painted-segment-editor";
import "./segmented-control";
import { studioActionStyles, studioBaseStyles, studioCardStyles, studioFormStyles } from "./studio-styles";
import type { DeviceCatalogue, GroupedContent, LibraryItem, LibrarySummary, PaletteContent } from "./types";
import { errorMessage, rgbToHex } from "./ui-utils";

type Group = GroupedContent["groups"][number];
type Change = (value: GroupedContent, interaction?: LivePreviewInteraction) => void;
interface Library {
  api: EffectStudioApi;
  admin: boolean;
  items: LibrarySummary[];
  available: (item: LibrarySummary) => boolean;
  effectId?: string;
}

export function renderBulbGroups(content: GroupedContent, catalogue: DeviceCatalogue, segments: number, disabled: boolean, change: Change, library?: Library) {
  return html`<govee-bulb-editor .content=${content} .catalogue=${catalogue} .segments=${segments}
    .disabled=${disabled} .change=${change} .library=${library}></govee-bulb-editor>`;
}

function preview(child: Group["child"] | undefined, catalogue: DeviceCatalogue) {
  return html`<span aria-hidden="true" class="globe ${child ? "" : "off"}">${child ? face(child, catalogue) : nothing}</span>`;
}

const ARROWS = { up: "↑", down: "↓", both: "↕", still: "" };

/** Speed only sets a relative pace: the light takes a number, not a time. Only directions the light defines are drawn as movement; other effects change colour in place. */
export function motionDirection(child: PaletteContent, catalogue: DeviceCatalogue): keyof typeof ARROWS {
  const id = catalogue.palette?.effects.find(effect => effect.family === child.family)
    ?.variations.find(variation => variation.variant === child.variant)?.id;
  return id === "up" || id === "down" || id === "both" ? id : "still";
}

function face(child: Group["child"], catalogue: DeviceCatalogue) {
  if (child.kind === "palette") {
    const direction = motionDirection(child, catalogue);
    const still = direction === "still";
    const loop = (still ? child.palette : [...child.palette, ...child.palette]).map(rgbToHex);
    const hold = still ? 0.7 : 1;
    const stops = loop.map((colour, i) => `${colour} ${i * 100 / loop.length}% ${(i + hold) * 100 / loop.length}%`);
    if (still) stops.push(loop[0]);
    const seconds = (still ? 2 : 1) * (8 - child.speed * 0.065);
    const band = html`<span style="background-image:linear-gradient(${stops.join(",")});animation-duration:${seconds}s"></span>`;
    return html`<span class="motion ${direction}" data-arrow=${ARROWS[direction]}>${band}${direction === "both" ? band : nothing}</span>`;
  }
  if (!catalogue.drawing) return nothing;
  const { width, height } = catalogue.drawing;
  const layers = child.mode === "animation" ? child.layers.slice(0, 1) : child.layers;
  return svg`<svg aria-hidden="true" viewBox="0 0 ${width} ${height}">
    ${layers[0].pixels.map((_, index) => {
      if (!editable(layers[0].target, index, width)) return nothing;
      const y = Math.floor(index / width);
      const colour = layers.find(layer => layer.pixels[index])?.pixels[index] ?? child.background;
      return svg`<circle cx=${index % width + rowOffset(width, y) + 0.5} cy=${y + 0.5} r=".47" fill=${rgbToHex(colour)}/>`;
    })}
  </svg>`;
}

class BulbEditor extends PaintedStrip {
  @property({ attribute: false }) content!: GroupedContent;
  @property({ attribute: false }) catalogue!: DeviceCatalogue;
  @property({ attribute: false }) change!: Change;
  @property({ attribute: false }) library?: Library;
  @property({ type: Number }) segments = 0;
  @state() private selected = 0;
  @state() private inspecting = false;
  @state() private busy = false;
  @state() private message = "";
  private readonly originals = new Map<string, LibraryItem>();

  private get active() { return Math.min(this.selected, this.content.groups.length - 1); }
  private get locked() { return this.disabled || this.busy; }

  private pick(index: number) {
    this.selected = index;
    this.inspecting = false;
    this.message = "";
  }

  protected selectSegment(index: number, interaction: LivePreviewInteraction) {
    if (this.locked) return;
    if (this.inspecting) {
      if (interaction === "committed") {
        const owner = this.content.groups.findIndex(group => group.bulbs.includes(index + 1));
        if (owner >= 0) this.pick(owner);
        else this.message = `Bulb ${index + 1} is unassigned.`;
      }
      return;
    }
    const bulb = index + 1;
    const groups = this.content.groups.map((group, i) => {
      const bulbs = group.bulbs.filter(n => n !== bulb);
      if (i === this.active) bulbs.push(bulb);
      return { ...group, bulbs: bulbs.sort((a, b) => a - b) };
    });
    this.change({ kind: "grouped", groups }, interaction);
  }

  private fill(bulbs: number[]) {
    this.inspecting = false;
    this.change({ kind: "grouped", groups: this.content.groups.map((group, i) => ({ ...group, bulbs: i === this.active ? bulbs : [] })) });
  }

  private replaceDesign(group: Group, interaction?: LivePreviewInteraction) {
    this.change({ kind: "grouped", groups: this.content.groups.map((item, i) => i === this.active ? group : item) }, interaction);
  }

  private add(group: Group) {
    this.pick(this.content.groups.length);
    this.change({ kind: "grouped", groups: [...this.content.groups, { ...group, bulbs: [] }] });
  }

  private name(group: Group, index: number) {
    if (group.name !== undefined) return group.name;
    return `Design ${index + 1}`;
  }

  private compatible(item: LibraryItem): item is LibraryItem & { content: Group["child"] } {
    const child = item.content;
    if (child.kind === "drawing") return !!this.catalogue.drawing;
    return child.kind === "palette" && !!this.catalogue.palette?.effects.some(effect => effect.family === child.family && effect.grouped !== false);
  }

  private available(id: string) {
    return this.library?.items.find(item => item.id === id && this.library?.available(item));
  }

  protected override updated() {
    for (const { design_id: id } of this.content.groups) {
      if (!id) continue;
      const summary = this.available(id);
      if (!summary || this.originals.get(id)?.version === summary.version || this.loading.has(id)) continue;
      this.loading.add(id);
      void this.load(summary, false);
    }
  }

  private readonly loading = new Set<string>();

  private async load(summary: LibrarySummary, add: boolean) {
    if (!this.library) return;
    const draft = this.content;
    if (add) this.busy = true;
    try {
      const item = await this.library.api.item(summary.id);
      if (item.version !== this.available(item.id)?.version) return;
      this.originals.set(item.id, item);
      if (!this.compatible(item)) {
        this.message = "This saved design cannot be used in bulb groups.";
      } else if (add && draft === this.content && this.isConnected) {
        this.add({ bulbs: [], child: structuredClone(item.content), name: item.name, design_id: item.id, design_version: item.version });
      }
      this.requestUpdate();
    } catch (error) {
      this.message = errorMessage(error);
    } finally {
      if (add) this.busy = false;
      this.loading.delete(summary.id);
    }
  }

  private resolve(group: Group) {
    if (!group.design_id || group.designDraft) return group;
    const item = this.originals.get(group.design_id);
    return item && this.available(item.id)?.version === item.version && this.compatible(item)
      ? { ...group, child: item.content, name: item.name, design_version: item.version } : group;
  }

  private async save(group: Group, original?: LibraryItem) {
    if (!this.library?.admin || this.locked) return;
    const draft = this.content;
    const name = this.name(group, this.active).trim();
    if (!name || this.library.items.some(item => item.id !== original?.id && item.name.toLowerCase() === name.toLowerCase())) {
      this.message = "Choose a unique design name.";
      return;
    }
    this.busy = true;
    try {
      const api = this.library.api;
      const item = original ? await api.updateItem(original, name, group.child, () => false) : await api.createItem(name, group.child, () => false);
      if (!this.isConnected || this.content !== draft || !this.compatible(item)) return;
      this.originals.set(item.id, item);
      this.replaceDesign({ bulbs: group.bulbs, child: item.content, name: item.name, design_id: item.id, design_version: item.version });
      this.message = "Design saved. Undo changes this draft only, not the library.";
    } catch (error) {
      this.message = errorMessage(error);
    } finally {
      this.busy = false;
    }
  }

  protected override render() {
    const groups = this.content.groups.map(group => this.resolve(group));
    const active = groups[this.active];
    const bulbs = Array.from({ length: this.catalogue.grouped_positions ?? 0 }, (_, i) => i + 1);
    const saved = this.library?.items.filter(item => (item.kind === "palette" || item.kind === "drawing") &&
      this.library?.available(item) && !groups.some(group => group.design_id === item.id));
    if (!active || !bulbs.length) return html`<p>Bulb designs unavailable.</p>`;
    const name = this.name(active, this.active) || "Untitled";
    return html`
      <section class="card">
        <h3 class="section-title">Choose or make a bulb</h3>
        <div class="choices brushes" role="group" aria-label="Designs">
          ${groups.map((group, i) => html`<button class="secondary" aria-pressed=${this.active === i}
            ?disabled=${this.locked} @click=${() => this.pick(i)}>
            ${preview(group.child, this.catalogue)}${this.name(group, i) || "Untitled"}${group.designDraft ? " *" : ""}
          </button>`)}
          <button class="secondary new" ?disabled=${this.locked} @click=${() => {
            const draft = blankCustomEffect("grouped", this.catalogue);
            if (draft.kind === "grouped") this.add(draft.groups[0]);
          }}><span aria-hidden="true">+</span>New bulb</button>
        </div>
        <div class="choices">
          <button class="paint-off" ?disabled=${this.locked} @click=${() =>
            this.add({ bulbs: [], child: structuredClone(active.child), name: `${name} copy` })}>Duplicate</button>
          ${saved?.length ? html`<label class="field"><select aria-label="Add from saved" ?disabled=${this.locked}
            @change=${(event: Event) => {
              const select = event.target as HTMLSelectElement;
              const item = saved.find(candidate => candidate.id === select.value);
              select.value = "";
              if (item) void this.load(item, true);
            }}><option value="">Add from saved</option>${saved.map(item => html`<option value=${item.id}>${item.name}</option>`)}</select></label>` : nothing}
        </div>
        ${this.message ? html`<p role="status">${this.message}</p>` : nothing}
      </section>
      ${keyed(this.active, this.editor(active))}
      <section class="card">
        <div class="choices tools">
          <h3 class="section-title" aria-live="polite">${this.inspecting ? "Tap a bulb to edit its design" : `Place ${name} on the string`}</h3>
          <button class="paint-off" aria-pressed=${this.inspecting} ?disabled=${this.locked}
            @click=${() => { this.inspecting = !this.inspecting; }}>
            <svg viewBox="0 0 24 24" aria-hidden="true"><path d="m12 7 5-5a3 3 0 0 1 4 4l-5 5M9 5l10 10M11 7 3 15l-1 6 6-1 8-8"/></svg>
            Pick design</button>
          ${fillActions(this.locked || this.inspecting, () => this.fill(bulbs), () => this.fill([]))}
        </div>
        <div class="string" @pointerdown=${this.pointerStarted} @pointermove=${this.pointerMoved}
          @pointerup=${this.pointerCompleted} @pointercancel=${this.pointerCompleted} @click=${this.segmentClicked}>
          ${bulbs.map(n => {
            const index = groups.findIndex(group => group.bulbs.includes(n));
            const group = groups[index];
            return html`<button class="bulb" data-segment=${n - 1} ?disabled=${this.locked}
              aria-label="Bulb ${n}, ${group ? this.name(group, index) : "off"}">
              ${preview(group?.child, this.catalogue)}${n}
            </button>`;
          })}
        </div>
        ${this.segments > bulbs.length ? html`<p>Each bulb here is the matching one on every string.</p>` : nothing}
        ${groups.some(group => !group.bulbs.length) ? html`<p>Designs not placed on a bulb stay in this draft only.</p>` : nothing}
      </section>`;
  }

  private editor(group: Group) {
    const { child, bulbs, design_id: id } = group;
    const catalogue = this.catalogue;
    const disabled = this.locked;
    const original = id ? this.originals.get(id) : undefined;
    const linked = original && this.compatible(original) && this.available(original.id)?.version === original.version;
    const name = this.name(group, this.active);
    const effects = this.library?.items.filter(item => item.kind === "grouped" && item.id !== this.library?.effectId) ?? [];
    const impact = effects.some(item => !item.design_ids) ? undefined : effects.filter(item => id && item.design_ids?.includes(id));
    const edit = (patch: Partial<Group>, interaction?: LivePreviewInteraction) =>
      this.replaceDesign({ ...group, ...patch, ...(id ? { designDraft: true } : {}) }, interaction);
    const change = (next: ReturnType<typeof blankCustomEffect>) => {
      if (next.kind === "palette" || next.kind === "drawing") edit({ child: next });
    };
    return html`
      <section class="card design">
        ${child.kind === "palette" ? html`<div class="stage">${preview(child, catalogue)}</div>` : nothing}
        <div class="details">
        <h3 class="section-title">Design this bulb</h3>
        ${catalogue.drawing ? html`<govee-segmented-control label="This bulb shows" .value=${child.kind} .disabled=${disabled}
          .options=${[{ value: "palette", label: "Moving colours" }, { value: "drawing", label: "Drawing" }]}
          @value-changed=${(event: CustomEvent<{ value: string }>) => {
            if (event.detail.value !== child.kind) change(blankCustomEffect(event.detail.value as "palette" | "drawing", catalogue,
              event.detail.value === "palette" ? catalogue.palette?.effects.find(effect => effect.grouped !== false)?.family : undefined));
          }}></govee-segmented-control>` : nothing}
        <div class="choices">
          <label class="field"><span class="parameter-label">Design name</span><input .value=${name} ?disabled=${disabled}
            @input=${(e: Event) => edit({ name: (e.target as HTMLInputElement).value }, "changing")}
            @change=${(e: Event) => edit({ name: (e.target as HTMLInputElement).value }, "committed")}></label>
          ${child.kind === "palette" ? html`<label class="field"><span class="parameter-label">Effect</span><select ?disabled=${disabled}
            @change=${(event: Event) => change(blankCustomEffect("palette", catalogue, Number((event.target as HTMLSelectElement).value)))}>
            ${catalogue.palette?.effects.filter(effect => effect.grouped !== false).map(effect => html`<option value=${effect.family}
              .selected=${child.family === effect.family}>${effect.label}</option>`)}
          </select></label>` : nothing}
          ${id ? html`<button class="paint-off" ?disabled=${disabled} @click=${() => this.replaceDesign({ bulbs, child, name })}>Unlink</button>` : nothing}
          ${this.library?.admin && !id ? html`<button class="paint-off" ?disabled=${disabled}
            @click=${() => void this.save(group)}>Add to library</button>` : nothing}
        </div>
        <p>${bulbs.length ? `${bulbs.length} ${bulbs.length === 1 ? "bulb" : "bulbs"}` : "Not on a bulb yet"}
          ${id ? html` · ${!linked ? "Design unavailable. Reload this effect." :
          original.version !== group.design_version ? "The library changed. Unlink or save under a new name." :
          impact === undefined ? "Other uses unknown. Unlink to edit." :
          `Linked to ${original.name}${impact.length ? ` · Used by ${impact.length} more: ${impact.map(item => item.name).join(", ")}` : ""}`}` : " · Only in this effect"}</p>
        ${id && group.designDraft ? html`<div class="choices">
          ${this.library?.admin ? html`<button class="secondary" ?disabled=${disabled || !linked || original?.version !== group.design_version || impact === undefined}
            @click=${() => void this.save(group, original)}>Update shared design</button>` : nothing}
          <span>Unlink to change only this effect.</span>
        </div>` : nothing}
        </div>
      </section>
      ${child.kind === "palette" ? html`<govee-custom-effect-editor .content=${child} .catalogue=${catalogue} .disabled=${disabled}
        @content-changed=${(event: CustomEvent<{ content: PaletteContent; interaction?: LivePreviewInteraction }>) => {
          event.stopPropagation();
          edit({ child: event.detail.content }, event.detail.interaction);
        }}></govee-custom-effect-editor>`
        : catalogue.drawing ? renderDrawing(child, catalogue.drawing, disabled, value => edit({ child: value }))
          : html`<p>Drawing is unavailable on this controller.</p>`}`;
  }

  static override styles = [studioBaseStyles, studioCardStyles, studioActionStyles, studioFormStyles, bulbStyles, bulbStringStyles, css`
    :host { display: grid; gap: var(--studio-section-gap); min-width: 0; }
    .globe { width: var(--studio-swatch-size); pointer-events: none; }
    .motion, .motion span { position: absolute; inset: 0; border-radius: inherit; overflow: hidden; }
    .motion span { border-radius: 0; background-size: 100% 200%; animation: linear infinite; }
    .up span, .both span { animation-name: rise; }
    .down span, .both span + span { animation-name: fall; }
    .both span { bottom: 50%; }
    .both span + span { inset: 50% 0 0; }
    .still span { background-size: 100% 4000%; animation-name: rise; }
    @keyframes rise { from { background-position-y: 0; } to { background-position-y: 100%; } }
    @keyframes fall { from { background-position-y: 100%; } to { background-position-y: 0; } }
    .motion::after { content: attr(data-arrow); position: absolute; inset: 0; display: grid; place-items: center; color: white; text-shadow: 0 1px 3px #111; font-size: var(--studio-page-heading-size); }
    @media (prefers-reduced-motion: reduce) {
      .motion span { animation: none; }
      .still span { background-size: 100% 100%; }
    }
    .card { container-type: inline-size; }
    .stage { display: grid; place-items: center; padding: 28px 0 var(--studio-section-gap); }
    .stage .globe { width: 168px; }
    .stage .motion::after { font-size: 56px; }
    .details { display: grid; gap: var(--studio-control-gap); min-width: 0; }
    .details .section-title, .details p { margin: 0; }
    .new span { font-size: var(--studio-page-heading-size); line-height: 1; color: var(--studio-blue); }
    .new { min-height: 50px; border-style: dashed; }
    :host { container: bulbs / inline-size; }
    @container bulbs (width >= 640px) {
      .design:has(.stage) { display: grid; grid-template-columns: 240px minmax(0, 1fr); align-items: center; gap: var(--studio-section-gap); }
    }
    .choices, .secondary { display: flex; flex-wrap: wrap; align-items: center; gap: var(--studio-compact-gap); }
    .choices { align-items: end; }
    .tools .section-title { margin: 0 auto 0 0; align-self: center; }
    .tools svg { width: var(--studio-icon-size); height: var(--studio-icon-size); fill: none; stroke: currentColor; stroke-width: 1.75; }
    .brushes { align-items: stretch; margin-top: var(--studio-control-gap); margin-bottom: var(--studio-control-gap); }
    .choices .field { flex: 1 1 auto; }
    .choices .field select { text-overflow: ellipsis; }
    .choices > * { min-width: 0; max-width: 100%; overflow-wrap: anywhere; margin: 0; }
    .choices button { min-height: var(--studio-control-height); }
    .choices .secondary { padding: var(--studio-compact-gap) var(--studio-control-gap); }
    @container (width < 540px) {
      .tools .section-title { width: 100%; }
      .choices button { padding-inline: var(--studio-tight-gap); font-size: var(--studio-subheading-size); }
      .choices > button { flex: 1 1 auto; justify-content: center; }
      .brushes > button { flex: 1 1 42%; }
    }
    .choices [aria-pressed=true] { border-color: var(--studio-blue); background: var(--studio-blue-soft); box-shadow: inset 0 0 0 1px var(--studio-blue); }
    p { margin: var(--studio-control-gap) 0 0; color: var(--studio-muted); font-size: var(--studio-subheading-size); line-height: var(--studio-body-line-height); overflow-wrap: anywhere; }
  `];
}

customElements.define("govee-bulb-editor", BulbEditor);
