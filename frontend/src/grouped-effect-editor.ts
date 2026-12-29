import { css, html, nothing, svg, type PropertyValues } from "lit";
import { property, state } from "lit/decorators.js";
import type { EffectStudioApi } from "./api";
import { bulbStringStyles, bulbStyles } from "./bulb-styles";
import "./custom-effect-editor";
import { renderDrawing } from "./drawing-editor";
import { blankDrawing, editable, rowOffset } from "./drawing-model";
import { blankCustomEffect, carryChoices, type CarriedChoices } from "./effect-editor-model";
import type { LivePreviewInteraction } from "./live-preview-controller";
import { bulbGlobe, PaintedStrip } from "./painted-segment-editor";
import { SavedLooks } from "./saved-looks";
import "./segmented-control";
import "./single-colour-field";
import { studioActionStyles, studioBaseStyles, studioCardStyles, studioFormStyles } from "./studio-styles";
import type { BulbColours, DeviceCatalogue, GroupedContent, LibraryItem, LibrarySummary, PaletteContent, RGB, BulbLook } from "./types";
import { clamp, errorMessage, rgbToHex } from "./ui-utils";

type Group = GroupedContent["groups"][number];
type Change = (value: GroupedContent, interaction?: LivePreviewInteraction) => void;
interface Library {
  configEntryId?: string;
  api: EffectStudioApi;
  admin: boolean;
  items: LibrarySummary[];
  available: (item: LibrarySummary) => boolean;
  effectId?: string;
  saved: () => void;
  remove: (look: LibraryItem, shown: Group[]) => Promise<void>;
}

export function renderBulbGroups(content: GroupedContent, catalogue: DeviceCatalogue, disabled: boolean, change: Change, library?: Library) {
  return html`<govee-bulb-editor .content=${content} .catalogue=${catalogue}
    .disabled=${disabled} .change=${change} .library=${library}></govee-bulb-editor>`;
}

function preview(child: Group["child"] | undefined, catalogue: DeviceCatalogue) {
  return html`<span aria-hidden="true" class="globe ${child ? "" : "off"}">${child ? face(child, catalogue) : nothing}</span>`;
}

const ARROWS = { up: "↑", down: "↓", both: "↕", still: "" };

/** Speed only sets a relative pace: the light takes a number, not a time. Only a style the light says moves is drawn moving. */
function motionDirection(child: PaletteContent, catalogue: DeviceCatalogue): keyof typeof ARROWS {
  return catalogue.palette?.effects.find(effect => effect.family === child.family)
    ?.styles.find(option => option.style === child.style)?.motion ?? "still";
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
  const moving = child.mode === "animation" && child.layers.length > 1 && !matchMedia("(prefers-reduced-motion: reduce)").matches;
  const frames = moving ? child.layers.map(layer => [layer]) : [child.mode === "animation" ? child.layers.slice(0, 1) : child.layers];
  const total = child.layers.reduce((sum, layer) => sum + layer.duration, 0);
  const starts = child.layers.map((_, i) => child.layers.slice(0, i).reduce((sum, layer) => sum + layer.duration, 0) / total);
  return svg`<svg aria-hidden="true" viewBox="0 0 ${width} ${height}">
    ${frames.map((layers, frame) => svg`<g>
      ${moving ? svg`<animate attributeName="visibility" calcMode="discrete" repeatCount="indefinite" dur="${total}ms"
        values=${frames.map((_, i) => i === frame ? "visible" : "hidden").join(";")} keyTimes=${starts.join(";")}/>` : nothing}
      ${layers[0].pixels.map((_, index) => {
        if (!editable(layers[0].target, index, catalogue.drawing!)) return nothing;
        const y = Math.floor(index / width);
        const colour = layers.find(layer => layer.pixels[index])?.pixels[index] ?? child.background;
        return svg`<circle cx=${index % width + rowOffset(catalogue.drawing!, y) + 0.5} cy=${y + 0.5} r=".47" fill=${rgbToHex(colour)}/>`;
      })}</g>`)}
  </svg>`;
}

const icon = (path: string) => html`<svg viewBox="0 0 24 24" aria-hidden="true"><path d=${path}></path></svg>`;
const SAVE = icon("M4 4h12l4 4v12H4ZM8 4v5h7V4M7 20v-7h10v7");
const RENAME = icon("M4 20l1-5L16 4l4 4L9 19l-5 1Z");
const DELETE = icon("M3 6h18M9 6V3h6v3M6 6l1 15h10l1-15M10 10v7m4-7v7");

type DrawingContent = Extract<Group["child"], { kind: "drawing" }>;

function blend<T extends number[]>(colours: T[], position: number): T {
  const at = position * (colours.length - 1);
  const from = Math.min(Math.floor(at), Math.max(0, colours.length - 2));
  const to = colours[from + 1] ?? colours[from];
  return colours[from].map((channel, c) => Math.round(channel + (to[c] - channel) * (at - from))) as T;
}

function sameDrawing(a: DrawingContent, b: DrawingContent) {
  const order = ({ mode, background, brightness, layers }: DrawingContent) => [mode, background, brightness,
    layers.map(({ role, target, action, speed, duration, priority, pixels }) => [role, target, action, speed, duration, priority, pixels])];
  return JSON.stringify(order(a)) === JSON.stringify(order(b));
}

type Look = BulbLook;
const LOOKS: Look[] = ["off", "one", "three", "moving", "drawing"];
const same = (a: unknown, b: unknown) => JSON.stringify(a) === JSON.stringify(b);

class BulbEditor extends PaintedStrip {
  @property({ attribute: false }) content!: GroupedContent;
  @property({ attribute: false }) catalogue!: DeviceCatalogue;
  @property({ attribute: false }) change!: Change;
  @property({ attribute: false }) library?: Library;
  @state() private chosen: number[] = [];
  @state() private look?: Look;
  @state() private zone = 0;
  @state() private dialog?: "new" | "rename" | "delete";
  @state() private newName = "";
  @state() private busy = false;
  @state() private message = "";
  private readonly looks = new SavedLooks(this, () => this.library && {
    api: this.library.api, items: this.saved, listed: this.chosen.length > 0,
    linked: new Set(this.content.groups.flatMap(group => group.design_id ?? [])),
  });
  /** What each look was set to for the chosen bulbs, so trying another look loses nothing. */
  private readonly tried = new Map<Look, Omit<Group, "bulbs">>();
  /** What was changed while switching effect, kept by each group of bulbs for this draft. */
  private readonly carried = new Map<string, CarriedChoices>();

  /** The content last sent up; anything else arriving is an Undo or another effect. */
  private emitted?: string;

  protected override willUpdate(changed: PropertyValues) {
    if (!changed.has("content") || JSON.stringify(this.content) === this.emitted) return;
    this.emitted = undefined;
    this.look = undefined;
    this.tried.clear();
    this.carried.clear();
  }

  private get locked() { return this.disabled || this.busy; }
  private get groups() { return this.content.groups.map(group => this.resolve(group)); }
  private groupOf(bulb: number) { return this.groups.find(group => group.bulbs.includes(bulb)); }

  /** The first chosen bulb is the one being edited; the others take its changes. */
  private choose(bulbs: number[]) {
    const edited = this.chosen[0];
    this.chosen = bulbs;
    this.message = "";
    if (bulbs[0] === edited) return;
    this.look = undefined;
    this.dialog = undefined;
    this.tried.clear();
  }

  private from?: number;
  private modifier?: "add" | "range";

  private range(from: number, to: number) {
    const step = to < from ? -1 : 1;
    return Array.from({ length: Math.abs(to - from) + 1 }, (_, i) => from + i * step);
  }

  private toggle(bulb: number) {
    if (!this.chosen.includes(bulb)) this.choose([...this.chosen, bulb]);
    else if (this.chosen.length > 1) this.choose(this.chosen.filter(n => n !== bulb));
  }

  protected override pointerStarted(event: PointerEvent) {
    if (event.isPrimary) {
      this.from = undefined;
      this.dragging = this.cancelled = false;
    }
    this.modifier = event.shiftKey ? "range" : event.ctrlKey || event.metaKey ? "add" : undefined;
    super.pointerStarted(event);
  }

  private pointerCancelled(event: PointerEvent) {
    this.cancelled = this.from !== undefined;
    this.pointerCompleted(event);
  }

  protected selectSegment(index: number, interaction: LivePreviewInteraction) {
    if (this.locked) return;
    const bulb = index + 1;
    if (interaction === "changing") {
      this.from ??= bulb;
      if (bulb !== this.from || this.dragging) {
        this.dragging = true;
        this.choose(this.range(this.from, bulb));
      }
      return;
    }
    const { cancelled, dragging, modifier } = this;
    this.from = this.modifier = undefined;
    this.dragging = this.cancelled = false;
    if (dragging || cancelled) return;
    if (modifier === "add") this.toggle(bulb);
    else if (modifier === "range" && this.chosen.length) this.choose(this.range(this.chosen[0], bulb));
    else this.choose([bulb]);
  }
  private dragging = false;
  private cancelled = false;

  /** Gives the bulbs one look, leaving other bulbs that shared their old look alone. */
  private apply(next: Omit<Group, "bulbs"> | undefined, interaction?: LivePreviewInteraction, targets = this.chosen) {
    const groups = this.content.groups
      .map(group => ({ ...group, bulbs: group.bulbs.filter(n => !targets.includes(n)) }))
      .filter(group => group.bulbs.length);
    if (next) {
      const twin = groups.find(({ bulbs: _bulbs, ...rest }) => same(rest, next));
      if (twin) twin.bulbs = [...twin.bulbs, ...targets].sort((a, b) => a - b);
      else groups.push({ ...next, bulbs: [...targets].sort((a, b) => a - b) });
    }
    const content: GroupedContent = { kind: "grouped", groups };
    this.emitted = JSON.stringify(content);
    this.change(content, interaction);
  }

  private edit(child: Group["child"], interaction?: LivePreviewInteraction) {
    const current = this.groupOf(this.chosen[0]);
    this.apply(current?.design_id
      ? { child, name: current.name, design_id: current.design_id, design_version: current.design_version, designDraft: true }
      : { child }, interaction);
  }

  private still(colours: RGB[]): DrawingContent {
    const surface = this.catalogue.drawing!;
    const child = blankDrawing(surface);
    child.layers.length = 1;
    child.background = this.catalogue.grouped_starts!.background;
    const { speed, action } = this.catalogue.grouped_starts!.still;
    Object.assign(child.layers[0], { speed, action });
    child.layers[0].pixels = child.layers[0].pixels.map((_, i) => editable(child.layers[0].target, i, surface)
      ? blend(colours, Math.floor(i / surface.width) / (surface.height - 1)) : null);
    return child;
  }

  /** The one or three colours a still look was made from, when that is all it is.  No row shows the middle colour itself, so find one that gives these rows. */
  private colours(child: Group["child"]): RGB[] | undefined {
    if (child.kind !== "drawing" || child.layers.length !== 1 || !this.catalogue.drawing) return undefined;
    const { width, height } = this.catalogue.drawing;
    const rows = Array.from({ length: height }, (_, y) => child.layers[0].pixels[y * width]);
    if (!rows.every(row => row !== null)) return undefined;
    const top = rows[0], bottom = rows[height - 1];
    const middle = top.map((_, c) => {
      const estimate = Math.round(top[c] + (rows[2][c] - top[c]) * (height - 1) / 4);
      return [0, 1, -1, 2, -2].map(offset => clamp(estimate + offset, 0, 255)).find(value =>
        rows.every((row, y) => blend([[top[c]], [value], [bottom[c]]], y / (height - 1))[0] === row[c])) ?? estimate;
    }) as RGB;
    return [[top], [top, middle, bottom]].find(colours => sameDrawing(this.still(colours), child));
  }

  private lookOf(group: Group | undefined): Look {
    return group ? this.kindOf(group) : "off";
  }

  private kindOf(group: Group): Look {
    if (group.child.kind === "palette") return "moving";
    const colours = this.colours(group.child);
    return colours ? colours.length === 1 ? "one" : "three" : "drawing";
  }

  private setLook(look: Look, group: Group | undefined) {
    const edited = this.look ?? this.lookOf(group);
    this.look = look;
    this.message = "";
    if (look === edited) return;
    if (group) {
      const { bulbs: _bulbs, ...current } = group;
      this.tried.set(edited, current);
    }
    this.apply(look === "off" ? undefined : this.tried.get(look) ?? { child: this.fresh(look, group) });
  }

  private fresh(look: Look, group: Group | undefined): Group["child"] {
    const colours = group && this.colours(group.child);
    if (look === "one" || look === "three") {
      const [top, middle, bottom] = this.catalogue.grouped_starts!.colours;
      const first = colours?.[0] ?? (group?.child.kind === "palette" ? group.child.palette[0] : top);
      return this.still(look === "one" ? [first] : [first, middle, bottom]);
    }
    const effect = blankCustomEffect("grouped", this.catalogue);
    if (look === "moving" && effect.kind === "grouped") return effect.groups[0].child;
    return { ...blankDrawing(this.catalogue.drawing!), background: this.catalogue.grouped_starts!.background };
  }

  private compatible(item: LibraryItem): item is LibraryItem & { content: Group["child"] } {
    const child = item.content;
    if (child.kind === "drawing") return !!this.catalogue.drawing;
    return child.kind === "palette" && !!this.catalogue.palette?.effects.some(effect => effect.family === child.family && effect.grouped !== false);
  }

  private available(id: string) {
    return this.library?.items.find(item => item.id === id && this.library?.available(item));
  }

  private get saved() {
    return this.library?.items.filter(item => (item.kind === "palette" || item.kind === "drawing") && this.library?.available(item)) ?? [];
  }

  protected override updated() {
    const dialog = this.renderRoot.querySelector("dialog");
    if (dialog && !dialog.open) dialog.showModal();
  }

  private resolve(group: Group) {
    if (!group.design_id || group.designDraft) return group;
    const item = this.looks.originals.get(group.design_id);
    return item && this.available(item.id)?.version === item.version && this.compatible(item)
      ? { ...group, child: item.content, name: item.name, design_version: item.version } : group;
  }

  private users(id: string) {
    return this.library?.items.filter(item => item.kind === "grouped" && item.id !== this.library?.effectId && item.design_ids?.includes(id)).map(item => item.name) ?? [];
  }

  private async removeLook(item: LibraryItem) {
    this.busy = true;
    try {
      await this.library!.remove(item, this.groups);
      this.looks.originals.delete(item.id);
      this.tried.clear();
      this.message = `Deleted ${item.name}.  Bulbs here keep its look.`;
    } catch (error) {
      this.message = errorMessage(error);
    } finally {
      this.busy = false;
      this.dialog = undefined;
    }
  }

  private link(item: LibraryItem) {
    if (!this.compatible(item)) return;
    this.message = "";
    this.look = undefined;
    this.apply({ child: structuredClone(item.content), name: item.name, design_id: item.id, design_version: item.version });
  }

  private async save(group: Group, name: string, original?: LibraryItem) {
    if (!this.library?.admin || this.locked) return;
    name = name.trim();
    if (!name || this.library.items.some(item => item.id !== original?.id && item.name.toLowerCase() === name.toLowerCase())) {
      this.message = name ? "That name is already used." : "Give the look a name.";
      return;
    }
    if (original && this.stale(group)) {
      this.message = `${original.name} changed elsewhere.  Choose it again to use that version, or save yours as a new look.`;
      return;
    }
    this.busy = true;
    try {
      const { api, configEntryId } = this.library;
      const content = original && !group.designDraft ? original.content as Group["child"] : group.child;
      const item = original
        ? await api.updateItem(original, name, content, () => false, configEntryId)
        : await api.createItem(name, content, () => false, configEntryId);
      this.looks.originals.set(item.id, item);
      const bulbs = original ? group.bulbs : group.bulbs.filter(n => this.chosen.includes(n));
      this.look ??= this.lookOf(group);
      if (!original || group.designDraft) {
        this.apply({ child: structuredClone(item.content) as Group["child"], name: item.name, design_id: item.id, design_version: item.version }, undefined, bulbs);
      }
      this.library.saved();
      this.dialog = undefined;
      this.message = `Saved ${item.name}.`;
    } catch (error) {
      this.message = errorMessage(error);
    } finally {
      this.busy = false;
    }
  }

  protected override render() {
    const count = this.catalogue.grouped_positions ?? 0;
    const bulbs = Array.from({ length: count }, (_, i) => i + 1);
    return html`
      <section class="card">
        <label class="tick all"><input type="checkbox" .checked=${this.chosen.length === count} .indeterminate=${this.chosen.length > 1 && this.chosen.length < count}
          ?disabled=${this.locked} @change=${() => this.choose(this.chosen.length === count ? this.chosen.slice(0, 1)
            : [...this.chosen, ...bulbs.filter(n => !this.chosen.includes(n))])}>All</label>
        <div class="string" @pointerdown=${this.pointerStarted} @pointermove=${this.pointerMoved}
          @pointerup=${this.pointerCompleted} @pointercancel=${this.pointerCancelled} @click=${this.segmentClicked}>
          ${bulbs.map(n => {
            const group = this.groupOf(n);
            const chosen = this.chosen.includes(n);
            return html`<div class="bulb ${chosen ? "chosen" : ""}">
              <button class="pick" data-segment=${n - 1} aria-pressed=${chosen} ?disabled=${this.locked}
                aria-label="Edit bulb ${n}, ${group ? group.name ?? this.catalogue.bulbs!.looks[this.lookOf(group)] : "off"}">${this.face(group)}</button>
              <label class="tick"><input type="checkbox" aria-label="Select bulb ${n}" .checked=${chosen} ?disabled=${this.locked}
                @change=${(event: Event) => { this.toggle(n); (event.target as HTMLInputElement).checked = this.chosen.includes(n); }}>${n}</label>
            </div>`;
          })}
        </div>
      </section>
      ${this.chosen.length ? this.panel() : nothing}`;
  }

  private face(group: Group | undefined) {
    const colours = group && this.colours(group.child);
    return colours ? bulbGlobe(colours.length === 1 ? colours[0] : colours as BulbColours) : preview(group?.child, this.catalogue);
  }

  private panel() {
    const group = this.groupOf(this.chosen[0]);
    const look = this.look ?? this.lookOf(group);
    return html`
      <section class="card look-card">
        <div class="stage ${this.chosen.length > 1 ? "many" : ""}">
          ${this.chosen.slice(1, 3).map(n => html`<div class="behind">${this.face(this.groupOf(n))}</div>`)}
          <div class="front">${this.face(group)}</div>
          ${this.chosen.length > 1 ? html`<span class="count">${this.chosen.length} bulbs</span>` : nothing}
        </div>
        <div class="details">
          <div class="looks" role="group" aria-label="Look">
            ${LOOKS.filter(value => this.catalogue.drawing || !["one", "three", "drawing"].includes(value)).map(value => html`
              <button class="secondary" aria-pressed=${look === value} ?disabled=${this.locked} @click=${() => this.setLook(value, group)}>${this.catalogue.bulbs!.looks[value]}</button>`)}
          </div>
          ${this.savedLooks(look, group)}
          <p class="note" role="status">${this.note(group)}</p>
        </div>
      </section>
      <div class="parameters">${this.parameters(look, group)}</div>
      ${this.renderDialog(group)}`;
  }

  /** An edited look whose saved copy has moved on since the edit began. */
  private stale(group: Group | undefined) { return !!group?.designDraft && this.original(group)?.version !== group.design_version; }

  private original(group: Group | undefined) { return group?.design_id ? this.looks.originals.get(group.design_id) : undefined; }

  private note(group: Group | undefined) {
    if (this.message) return this.message;
    const original = this.original(group);
    const users = original && group?.designDraft ? this.users(original.id) : [];
    if (users.length) return `Also used in ${users.join(", ")}.  Saving changes it there too.`;
    return this.chosen.some(n => this.groupOf(n)?.bulbs !== group?.bulbs) ? "The selected bulbs differ.  A change applies to all of them."
      : this.looks.failed(this.saved) ? "Some saved looks could not be loaded." : nothing;
  }

  private renderDialog(group: Group | undefined) {
    if (!this.dialog || !group) return nothing;
    const close = () => { this.dialog = undefined; this.message = ""; };
    const cancel = html`<button class="secondary" type="button" ?disabled=${this.busy} @click=${close}>Cancel</button>`;
    const original = this.original(group);
    const users = original ? this.users(original.id) : [];
    return html`<dialog class="dialog-card" aria-labelledby="look-dialog-title" @close=${close}
      @click=${(event: Event) => { if (event.target === event.currentTarget) close(); }}>
      ${this.dialog === "delete" && original ? html`<div class="dialog-body">
        <h2 id="look-dialog-title">Delete look?</h2>
        <p><strong>${original.name}</strong> will be permanently removed.  This cannot be undone.</p>
        ${users.length ? html`<p>${users.join(", ")} will use warm white instead.</p>` : nothing}
        <div class="dialog-actions">${cancel}
          <button class="danger delete-action" ?disabled=${this.busy} @click=${() => void this.removeLook(original)}>Delete look</button></div></div>`
      : html`<form class="dialog-body" @submit=${(event: Event) => { event.preventDefault(); void this.save(group, this.newName, this.dialog === "rename" ? original : undefined); }}>
        <h2 id="look-dialog-title">${this.dialog === "rename" ? "Rename Look" : "Save Look"}</h2>
        <label class="field"><span>Name</span><input aria-label="Name" maxlength="128" autocomplete="off" autofocus .value=${this.newName}
          @input=${(event: Event) => { this.newName = (event.target as HTMLInputElement).value; this.message = ""; }}></label>
        ${this.message ? html`<p role="alert">${this.message}</p>` : nothing}
        <div class="dialog-actions">${cancel}<button class="primary" ?disabled=${this.busy}>Save</button></div></form>`}
    </dialog>`;
  }

  private parameters(look: Look, group: Group | undefined) {
    const child = group?.child;
    if (look === "moving") return child?.kind === "palette" ? this.moving(child) : nothing;
    if (look === "drawing") return child?.kind === "drawing" ? renderDrawing(child, this.catalogue.drawing!, this.locked, value => this.edit(value)) : nothing;
    const colours = group && this.colours(group.child);
    if (look === "off" || !colours) return nothing;
    return html`<section class="card stack">
      ${look === "three" ? html`<govee-segmented-control label="Part of the bulb" .value=${this.zone} .disabled=${this.locked}
        .options=${this.catalogue.bulbs!.zones.map((label, value) => ({ label, value }))}
        @value-changed=${(event: CustomEvent<{ value: number }>) => { this.zone = event.detail.value; }}></govee-segmented-control>` : nothing}
      ${this.colourField(look, colours)}
    </section>`;
  }

  private savedLooks(look: Look, group: Group | undefined) {
    if (!this.library || look === "off") return nothing;
    const original = this.original(group);
    const changed = !!original && !!group?.designDraft;
    const ask = (dialog: typeof this.dialog, name = "") => { this.newName = name; this.message = ""; this.dialog = dialog; };
    const action = (label: string, glyph: unknown, disabled: boolean, click: () => void, danger = false) => html`
      <button class="icon-action ${danger ? "delete" : ""}" title=${label} aria-label=${label} ?disabled=${this.locked || disabled} @click=${click}>${glyph}</button>`;
    return html`<div role="group" aria-label="Saved looks">
      <span class="parameter-label">Saved looks</span>
      <div class="library">
        ${this.saved.map(summary => {
          const item = this.looks.originals.get(summary.id);
          if (!item || !this.compatible(item)) return nothing;
          const selected = original?.id === item.id;
          if (!selected && this.kindOf({ bulbs: [], child: item.content }) !== look) return nothing;
          return html`<button class="secondary" aria-pressed=${selected} ?disabled=${this.locked}
            @click=${() => { if (!selected || this.stale(group)) this.link(item); }}>${this.face({ bulbs: [], child: item.content })}${item.name}${
              selected && changed ? html`<span class="changed" aria-label="Unsaved changes">*</span>` : nothing}</button>`;
        })}
        ${this.looks.failed(this.saved) ? html`<button class="secondary" ?disabled=${this.locked} @click=${() => this.looks.retry()}>Try again</button>` : nothing}
        ${this.library.admin ? html`
          ${action("Save as new look", html`<span class="plus" aria-hidden="true">+</span>`, !group, () => ask("new", original ? `${original.name} copy` : ""))}
          <span class="actions-group">
            ${action("Save look", SAVE, !changed, () => void this.save(group!, original!.name, original))}
            ${action("Rename look", RENAME, !original || changed, () => ask("rename", original!.name))}
            ${action("Delete look", DELETE, !original, () => ask("delete"), true)}
          </span>` : nothing}
      </div></div>`;
  }

  private colourField(look: Look, stored: RGB[]) {
    const zones = this.catalogue.bulbs!.zones;
    const colours = look === "three" && stored.length === 1 ? zones.map(() => stored[0]) : stored;
    const zone = look === "three" ? this.zone : 0;
    const set = (colour: RGB, interaction: LivePreviewInteraction) => {
      const next = colours.map((value, i) => i === zone ? colour : value);
      this.look = look;
      this.edit(this.still(next), interaction);
    };
    return html`<govee-single-colour-field label=${look === "three" ? `${zones[zone]} colour` : "Colour"} .colour=${colours[zone]} .disabled=${this.locked}
      @colour-changing=${(event: CustomEvent<{ colour: RGB }>) => set(event.detail.colour, "changing")}
      @colour-changed=${(event: CustomEvent<{ colour: RGB }>) => set(event.detail.colour, "committed")}></govee-single-colour-field>`;
  }

  private moving(child: PaletteContent) {
    return html`<div><section class="card stack"><label class="field"><span class="parameter-label">Effect</span><select ?disabled=${this.locked}
        @change=${(event: Event) => {
          const next = blankCustomEffect("palette", this.catalogue, Number((event.target as HTMLSelectElement).value));
          if (next.kind !== "palette") return;
          const key = String(this.chosen);
          const record = this.carried.get(key) ?? {};
          this.carried.set(key, record);
          this.edit(carryChoices(record, this.catalogue, child, next));
        }}>${this.catalogue.palette?.effects.filter(effect => effect.grouped !== false).map(effect => html`<option value=${effect.family}
          .selected=${child.family === effect.family}>${effect.label}</option>`)}</select></label></section>
      <govee-custom-effect-editor .content=${child} .catalogue=${this.catalogue} .disabled=${this.locked}
        @content-changed=${(event: CustomEvent<{ content: PaletteContent; interaction?: LivePreviewInteraction }>) => {
          event.stopPropagation();
          this.edit(event.detail.content, event.detail.interaction);
        }}></govee-custom-effect-editor></div>`;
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
    .look-card { display: grid; gap: var(--studio-section-gap); }
    .stage { display: grid; place-items: center; align-self: start; padding-top: 24px; }
    .stage { position: relative; grid-template-areas: "bulb"; min-height: calc(24px + var(--stage-size)); --stage-size: 128px; }
    .stage > div { grid-area: bulb; display: grid; }
    .stage .globe { width: var(--stage-size); }
    .many .globe { width: calc(var(--stage-size) * 0.76); }
    .behind { transform: translateX(26px) scale(0.84); filter: brightness(0.6); }
    .behind + .behind { transform: translateX(-26px) scale(0.84); }
    .front { z-index: 1; }
    .count { position: absolute; z-index: 2; bottom: 0; padding: var(--studio-micro-gap) var(--studio-control-gap); border-radius: var(--studio-pill-radius);
      background: var(--studio-blue); color: var(--text-primary-color, #fff); font-size: var(--studio-parameter-label-size); font-weight: var(--studio-font-weight-semibold); }
    .stage .motion::after { font-size: 48px; }
    .details { display: grid; align-content: start; gap: var(--studio-control-gap); min-width: 0; }
    .icon-action { display: grid; place-items: center; width: var(--studio-compact-action-size); height: var(--studio-compact-action-size); padding: 0;
      border: var(--studio-border-width) solid var(--studio-border); border-radius: var(--studio-control-radius);
      color: var(--primary-text-color); background: var(--studio-card); cursor: pointer; }
    .icon-action svg { width: var(--studio-icon-size); height: var(--studio-icon-size); fill: none; stroke: currentColor; stroke-width: 1.75; stroke-linejoin: round; }
    .icon-action.delete { border-color: var(--studio-danger); color: var(--text-primary-color, #fff); background: var(--studio-danger); }
    .library { display: flex; flex-wrap: wrap; align-items: center; gap: var(--studio-tight-gap); margin-top: var(--studio-compact-gap); }
    .library .secondary { position: relative; padding: 0 var(--studio-control-gap); }
    .library .secondary .globe { margin-top: 4px; }
    .library [aria-pressed=true] { border-color: var(--studio-blue); background: var(--studio-blue-soft); }
    .changed, .plus { color: var(--studio-blue); font-size: var(--studio-heading-size); line-height: 1; }
    .actions-group { display: flex; gap: var(--studio-tight-gap); padding-left: var(--studio-control-gap); border-left: var(--studio-border-width) solid var(--studio-border); }
    .library .changed { position: absolute; top: 3px; right: 3px; line-height: 0.7; }
    @container (width < 440px) {
      .actions-group { padding: 0; border: 0; }
    }
    .details .note { margin: 0; min-height: calc(var(--studio-body-line-height) * 1em); }
    .parameters { min-height: 70vh; }
    .stack { display: grid; gap: var(--studio-section-gap); }
    .stack > .field, .stack > p { margin: 0; }
    dialog { width: min(440px, calc(100% - var(--studio-dialog-viewport-gutter))); padding: 0; border: var(--studio-border-width) solid var(--studio-border);
      border-radius: var(--studio-dialog-radius); color: var(--primary-text-color); background: var(--studio-card); }
    dialog::backdrop { background: rgb(0 0 0 / 45%); }
    .dialog-body { padding: var(--studio-dialog-padding); }
    .dialog-body h2 { margin: 0; font-size: var(--studio-heading-size); }
    .dialog-actions { display: flex; justify-content: flex-end; gap: var(--studio-action-gap); margin-top: var(--studio-dialog-padding); }
    :host { container: bulbs / inline-size; }
    @container bulbs (width >= 480px) {
      .look-card { grid-template-columns: 168px minmax(0, 1fr); }
      .stage { --stage-size: 152px; }
    }
    .string { row-gap: var(--studio-compact-gap); }
    .string { touch-action: pan-y; margin-top: 0; }
    .bulb { cursor: default; padding-bottom: 0; gap: 0; }
    .pick { display: grid; justify-items: center; width: 100%; padding: 0; border: 0; background: none; cursor: pointer; }
    .chosen .globe { outline: 3px solid var(--studio-blue); outline-offset: 3px; }
    .tick { display: flex; align-items: center; justify-content: center; gap: var(--studio-tight-gap); width: 100%; min-height: var(--studio-control-height);
      margin-top: var(--studio-micro-gap); font-size: var(--studio-parameter-label-size); cursor: pointer; }
    .tick input { width: 18px; height: 18px; margin: 0; accent-color: var(--studio-blue); cursor: inherit; }
    .tick.all { width: fit-content; margin: calc(-1 * var(--studio-compact-gap)) 0 0 auto; }
    .chosen .tick { color: var(--studio-blue); font-weight: var(--studio-font-weight-semibold); }
    .looks { display: grid; grid-template-columns: repeat(6, minmax(0, 1fr)); gap: var(--studio-compact-gap); }
    .looks button { grid-column: span 2; }
    .looks button:nth-child(n + 4) { grid-column: span 3; }
    .looks button { white-space: nowrap; justify-content: center; min-height: var(--studio-control-height); padding: 0 var(--studio-tight-gap); font-size: var(--studio-subheading-size); }
    @container (width < 440px) { .looks button { font-size: var(--studio-parameter-label-size); padding: 0; } }
    @container (width >= 720px) {
      .looks { grid-template-columns: repeat(5, minmax(0, 1fr)); }
      .looks button, .looks button:nth-child(n + 4) { grid-column: auto; }
    }
    .looks [aria-pressed=true] { border-color: var(--studio-blue); background: var(--studio-blue-soft); color: var(--studio-blue); }
    .choices, .secondary { display: flex; flex-wrap: wrap; align-items: center; gap: var(--studio-compact-gap); }
    .choices { align-items: end; }
    .tools .section-title { margin: 0 auto 0 0; align-self: center; }
    .tools svg { width: var(--studio-icon-size); height: var(--studio-icon-size); fill: none; stroke: currentColor; stroke-width: 1.75; }
    .choices .field { flex: 1 1 auto; }
    .choices .field select { text-overflow: ellipsis; }
    .choices > * { min-width: 0; max-width: 100%; overflow-wrap: anywhere; margin: 0; }
    .choices button { min-height: var(--studio-control-height); }
    .choices .secondary { padding: var(--studio-compact-gap) var(--studio-control-gap); }
    @container (width < 540px) {
      .tools .section-title { width: 100%; }
      .choices button { padding-inline: var(--studio-tight-gap); font-size: var(--studio-subheading-size); }
      .choices > button { flex: 1 1 auto; justify-content: center; }
    }
    .choices [aria-pressed=true] { border-color: var(--studio-blue); background: var(--studio-blue-soft); box-shadow: inset 0 0 0 1px var(--studio-blue); }
    p { margin: var(--studio-control-gap) 0 0; color: var(--studio-muted); font-size: var(--studio-subheading-size); line-height: var(--studio-body-line-height); overflow-wrap: anywhere; }
  `];
}

customElements.define("govee-bulb-editor", BulbEditor);
