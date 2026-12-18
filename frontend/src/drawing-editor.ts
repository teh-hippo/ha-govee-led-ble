import { css, html, LitElement, nothing, type PropertyValues } from "lit";
import { property, state } from "lit/decorators.js";
import { advancedEffectEditorStyles } from "./advanced-effect-editor-styles";
import {
  actions, banks, capacity, composition, editable, paintLine, reorder, retarget,
  type DrawingCatalogue, type DrawingContent, type DrawingLayer, type Role,
} from "./drawing-model";
import "./reorderable-strip";
import "./info-control";
import "./single-colour-field";
import "./segmented-control";
import "./slider-control";
import "./switch-control";
import type { RGB } from "./types";
import { clamp, rgbToHex } from "./ui-utils";

export { decodeDrawing, decodeDrawingCatalogue, type DrawingContent, type DrawingCatalogue } from "./drawing-model";

type Change = (content: DrawingContent) => void;
type Snapshot = { content: DrawingContent; selected: number };
type Tool = "paint" | "erase" | "gradient";
const layerName = (role: Role) => role === "overlay" ? "layer" : role;
const actionNames: Record<number, string> = {
  0: "Flash", 1: "Up", 2: "Down", 3: "Left", 4: "Right", 5: "Upper left", 6: "Upper right", 7: "Lower left", 8: "Lower right", 9: "Clockwise", 10: "Anticlockwise", 11: "None",
};

export function renderDrawing(content: DrawingContent, catalogue: DrawingCatalogue, disabled: boolean, change: Change, advanced: boolean) {
  return html`<govee-drawing-editor .content=${content} .catalogue=${catalogue} .disabled=${disabled}
    .change=${change} .advanced=${advanced}></govee-drawing-editor>`;
}

class DrawingEditor extends LitElement {
  @property({ attribute: false }) content!: DrawingContent;
  @property({ attribute: false }) catalogue!: DrawingCatalogue;
  @property({ attribute: false }) change!: Change;
  @property({ type: Boolean }) disabled = false;
  @property({ type: Boolean }) advanced = false;
  @state() private selected = 0;
  @state() private showAdvanced = false;
  @state() private targetWarning = "";
  @state() private tool: Tool = "paint";
  @state() private ink: RGB = [255, 0, 0];
  @state() private stop: RGB = [0, 0, 255];
  @state() private cursor = 0;
  @state() private anchor?: number;
  @state() private stroke?: { pointer: number; start: number; last: number; pixels: DrawingLayer["pixels"] };
  private past: Snapshot[] = [];
  private future: Snapshot[] = [];
  private emitted?: DrawingContent;

  private get layer() { return this.content.layers[this.selected]; }
  private get raster() { return this.catalogue.format === "raster"; }

  protected override willUpdate(changed: PropertyValues) {
    if (changed.has("content") && this.content !== this.emitted) {
      // The parent echoes a clone once. A subsequent equal draft is a new selection.
      if (!this.emitted || JSON.stringify(this.content) !== JSON.stringify(this.emitted)) {
        this.past = [];
        this.future = [];
        this.cursor = 0;
        this.select(0);
        this.tool = "paint";
        this.ink = [255, 0, 0];
        this.stop = [0, 0, 255];
        this.showAdvanced = this.advanced;
      }
      this.emitted = undefined;
    }
    if (changed.has("content") || changed.has("disabled")) {
      this.stroke = undefined;
      this.anchor = undefined;
    }
  }

  private select(index: number) {
    this.selected = index;
    this.targetWarning = "";
    this.stroke = undefined;
    this.anchor = undefined;
    if (!editable(this.layer.target, this.cursor, this.catalogue.width)) this.cursor = this.layer.pixels.findIndex(Boolean);
    if (this.cursor < 0) this.cursor = this.layer.target === "base" ? this.layer.pixels.length - this.catalogue.width : 0;
  }

  private apply({ content, selected }: Snapshot) {
    this.content = this.emitted = content;
    this.select(selected);
    this.change(content);
  }

  private commit(patch: Partial<DrawingContent>, selected = this.selected) {
    if (this.disabled) return;
    const content = { ...this.content, ...patch };
    if (JSON.stringify(content) === JSON.stringify(this.content)) return;
    this.past.push({ content: this.content, selected: this.selected });
    if (this.past.length > 50) this.past.shift();
    this.future = [];
    this.apply({ content, selected });
  }

  private history(redo: boolean) {
    if (this.disabled) return;
    const snapshot = (redo ? this.future : this.past).pop();
    if (!snapshot) return;
    (redo ? this.past : this.future).push({ content: this.content, selected: this.selected });
    this.apply(snapshot);
  }

  private patch(patch: Partial<DrawingLayer>) {
    const layers = this.content.layers.slice();
    layers[this.selected] = { ...this.layer, ...patch };
    this.commit({ layers });
  }

  private draw(from: number, to: number, pixels = this.layer.pixels) {
    return paintLine({ ...this.layer, pixels }, this.catalogue.width, from, to,
      this.tool === "erase" ? null : this.ink, this.tool === "gradient" ? this.stop : undefined);
  }

  private point(event: PointerEvent) {
    const bounds = (event.currentTarget as HTMLCanvasElement).getBoundingClientRect();
    const { width, height } = this.catalogue;
    const x = clamp(Math.floor((event.clientX - bounds.left) * width / bounds.width), 0, width - 1);
    const y = clamp(Math.floor((event.clientY - bounds.top) * height / bounds.height), 0, height - 1);
    return y * width + x;
  }

  private begin(event: PointerEvent) {
    if (this.disabled || this.stroke || event.button !== 0) return;
    const start = this.point(event);
    if (!editable(this.layer.target, start, this.catalogue.width)) return;
    const canvas = event.currentTarget as HTMLCanvasElement;
    canvas.setPointerCapture(event.pointerId);
    canvas.focus({ preventScroll: true });
    this.anchor = undefined;
    this.cursor = start;
    this.stroke = { pointer: event.pointerId, start, last: start, pixels: this.draw(start, start) };
  }

  private move(event: PointerEvent) {
    const stroke = this.stroke;
    if (!stroke || stroke.pointer !== event.pointerId) return;
    const last = this.point(event);
    if (last === stroke.last || !editable(this.layer.target, last, this.catalogue.width)) return;
    this.cursor = last;
    const pixels = this.tool === "gradient" ? this.draw(stroke.start, last) : this.draw(stroke.last, last, stroke.pixels);
    this.stroke = { ...stroke, last, pixels };
  }

  private finish(event: PointerEvent) {
    if (this.stroke?.pointer !== event.pointerId) return;
    if (event.type === "pointerup") {
      this.move(event);
      this.patch({ pixels: this.stroke.pixels });
    }
    this.stroke = undefined;
  }

  private key(event: KeyboardEvent) {
    if (this.disabled || this.stroke) return;
    const { width, height } = this.catalogue;
    let x = this.cursor % width;
    let y = Math.floor(this.cursor / width);
    if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "z") {
      this.history(event.shiftKey);
    } else {
      switch (event.key) {
        case "ArrowLeft": x--; break;
        case "ArrowRight": x++; break;
        case "ArrowUp": y--; break;
        case "ArrowDown": y++; break;
        case "Escape": this.anchor = undefined; break;
        case "Delete":
        case "Backspace":
          this.patch({ pixels: paintLine(this.layer, width, this.cursor, this.cursor, null) });
          break;
        case "Enter":
        case " ":
          if (this.tool === "gradient" && this.anchor === undefined) this.anchor = this.cursor;
          else {
            this.patch({ pixels: this.draw(this.anchor ?? this.cursor, this.cursor) });
            this.anchor = undefined;
          }
          break;
        default: return;
      }
      const index = clamp(y, 0, height - 1) * width + clamp(x, 0, width - 1);
      if (editable(this.layer.target, index, width)) this.cursor = index;
    }
    event.preventDefault();
    event.stopPropagation();
  }

  protected override updated() {
    const canvas = this.renderRoot.querySelector("canvas");
    const context = canvas?.getContext("2d");
    if (!context || !canvas) return;
    const { width } = this.catalogue;
    const size = canvas.width / width;
    const pixels = this.stroke?.pixels ?? this.layer.pixels;
    context.clearRect(0, 0, canvas.width, canvas.height);
    pixels.forEach((pixel, index) => {
      if (!editable(this.layer.target, index, width)) return;
      const x = index % width * size;
      const y = Math.floor(index / width) * size;
      context.fillStyle = rgbToHex(pixel ?? this.content.background);
      context.fillRect(x + 1, y + 1, size - 2, size - 2);
      if (!pixel) {
        context.fillStyle = "#8888";
        context.fillRect(x + size / 2 - 2, y + size / 2 - 2, 4, 4);
      }
      if (index === this.anchor || (index === this.cursor && canvas.matches(":focus-visible"))) {
        context.lineWidth = 2;
        context.strokeStyle = "black";
        context.strokeRect(x + 3, y + 3, size - 6, size - 6);
        context.strokeStyle = "white";
        context.strokeRect(x + 5, y + 5, size - 10, size - 10);
      }
    });
  }

  private colour(label: string, colour: RGB, update: (value: RGB) => void) {
    return html`<govee-single-colour-field .label=${label} .colour=${colour} .disabled=${this.disabled}
      @colour-changed=${({ detail }: CustomEvent<{ colour: RGB }>) => update(detail.colour)}></govee-single-colour-field>`;
  }

  private choices<T extends string>(label: string, value: T, values: T[], update: (value: T) => void, disabled = false) {
    const options = values.map(value => ({
      value, label: value === "overlay" ? (label === "Composition" ? "Layers" : "Layer") : value[0].toUpperCase() + value.slice(1),
    }));
    return html`<govee-segmented-control .label=${label} .hideLabel=${label === "Tool"} .value=${value} .options=${options} .disabled=${this.disabled || disabled}
      @value-changed=${({ detail }: CustomEvent<{ value: T }>) => update(detail.value)}></govee-segmented-control>`;
  }

  private slider(label: string, value: number, update: (value: number) => void, min = 1, max = 100, step = 1) {
    return html`<govee-slider-control .label=${label} .value=${value} .minimum=${min} .maximum=${max} .step=${step}
      .valueText=${String(value)} .disabled=${this.disabled}
      @value-changed=${({ detail }: CustomEvent<{ value: number; interaction: string }>) => {
        if (detail.interaction === "committed") update(detail.value);
      }}></govee-slider-control>`;
  }

  private bank(role: Role) {
    const name = layerName(role);
    const { layers } = this.content;
    const indices = layers.flatMap((layer, i) => layer.role === role ? [i] : []);
    const items = indices.map((index, i) => ({
      key: `${role}-${i}`, label: `${i + 1}`, ariaLabel: `${name} ${i + 1}`, disabled: this.disabled,
      ariaDescription: `${index === this.selected ? "Selected. " : ""}${actionNames[layers[index].action]}${role === "frame" ? `, ${layers[index].duration} ms` : ""}`,
    }));
    return html`<div>
      ${this.content.mode === "mixed" ? html`<span class="parameter-label">${name[0].toUpperCase() + name.slice(1)}</span>` : nothing}
      <govee-reorderable-strip class="layer-strip" .items=${items} .activeIndex=${indices.indexOf(this.selected)}
        .ariaLabel=${role === "overlay" ? "Layers" : `${role} layers`} .addLabel=${`Add ${name}`} .addDisabled=${this.disabled}
        .addHidden=${capacity(role, layers, this.catalogue) <= 0} .reorderDisabled=${this.disabled}
        @item-selected=${({ detail }: CustomEvent<{ index: number }>) => this.select(indices[detail.index])}
        @item-added=${() => this.commit({ layers: [...layers, { ...this.catalogue.content.layers[0], role }] }, layers.length)}
        @items-reordered=${({ detail }: CustomEvent<{ from: number; to: number }>) =>
          this.commit({ layers: reorder(layers, indices[detail.from], detail.to) }, indices[detail.to])}>
      </govee-reorderable-strip>
    </div>`;
  }

  private composition() {
    if ([9, 10].includes(this.layer.action)) {
      return html`<p class="muted">Choose a non-rotating action to add layers or frames.</p>`;
    }
    const { layers, mode } = this.content;
    const roles = banks(mode, this.raster);
    const full = layers.length > this.catalogue.max_layers;
    return html`<section class="card stack">
      ${this.choices("Composition", mode, this.catalogue.format === "curtain" ? ["overlay", "animation"] : ["overlay", "animation", "mixed"],
        mode => this.commit(composition(this.content, mode, this.catalogue)), full)}
      ${full ? html`<span class="muted">Reduce to ${this.catalogue.max_layers} layers to change composition.</span>` : nothing}
      ${roles.map(role => this.bank(role))}
      <div class="tools">
        <button class="secondary" ?disabled=${this.disabled || capacity(this.layer.role, layers, this.catalogue) <= 0}
          @click=${() => {
            const next = layers.slice();
            next.splice(this.selected + 1, 0, { ...this.layer });
            this.commit({ layers: next }, this.selected + 1);
          }}>Duplicate</button>
        <button class="danger" ?disabled=${this.disabled || layers.length === 1}
          @click=${() => this.commit({ layers: layers.filter((_, index) => index !== this.selected) }, Math.min(this.selected, layers.length - 2))}>
          Remove ${layerName(this.layer.role)}</button>
      </div>
    </section>`;
  }

  private detail() {
    const { target, role, priority, speed, duration, action } = this.layer;
    const { mode, layers } = this.content;
    const coordinates = this.catalogue.format === "coordinates";
    const roles = banks(mode, this.raster).filter(bank => bank === role || capacity(bank, layers, this.catalogue) > 0 || !this.raster);
    return html`<div class="selected-record-panel stack">
      ${this.showAdvanced && mode === "mixed" ? this.choices("Bank", role, roles, role => this.patch({ role, priority: 1 })) : nothing}
      ${this.showAdvanced && this.raster ? this.choices("Target", target, ["all", "lamp", "base"], target => {
        const next = retarget(this.layer, target);
        if (!next) {
          this.targetWarning = `Erase the painted cells on the ${target === "base" ? "lamp" : "base"} before changing the target to ${target}.`;
          return;
        }
        this.targetWarning = "";
        this.patch(next);
      }) : nothing}
      ${this.showAdvanced && this.targetWarning ? html`<span role="alert">${this.targetWarning}</span>` : nothing}
      <label class="field"><span>Action</span>
        <select ?disabled=${this.disabled} @change=${(event: Event) => this.patch({ action: Number((event.target as HTMLSelectElement).value) })}>
          ${actions(target, this.raster, coordinates && mode === "overlay" && layers.length === 1).map(id => html`<option value=${id} .selected=${action === id}>${actionNames[id]}</option>`)}
        </select>
      </label>
      ${this.slider("Speed", speed, speed => this.patch({ speed }), coordinates ? 1 : 0)}
      ${role === "frame" ? this.slider("Duration (ms)", duration, duration => this.patch({ duration }), 100, this.catalogue.duration_max, 10) : nothing}
      ${this.showAdvanced && !this.raster && mode === "mixed" && role === "overlay"
        ? this.slider("Priority", priority, priority => this.patch({ priority }), 1, 3) : nothing}
    </div>`;
  }

  protected override render() {
    const { width, height } = this.catalogue;
    const pixel = this.layer.pixels[this.cursor];
    const help = this.tool === "gradient"
      ? "Drag between two points. With arrow keys, press Space at each end. Escape cancels."
      : `Drag to ${this.tool}, or use the arrow keys and press Space to ${this.tool}.`;
    const instructions = `${help} Delete erases. Dots mark empty cells.`;
    const ordinal = this.content.layers.slice(0, this.selected + 1).filter(layer => layer.role === this.layer.role).length;
    return html`
      <div class="tools">
        <span>Advanced controls</span>
        <govee-switch-control label="Advanced controls" .checked=${this.showAdvanced} .disabled=${this.disabled}
          @checked-changed=${({ detail }: CustomEvent<{ checked: boolean }>) => this.showAdvanced = detail.checked}></govee-switch-control>
      </div>
      ${this.showAdvanced ? this.composition() : nothing}
      <section class="card stack">
        <div class="tools">
          <h3 class="section-title">Drawing · ${layerName(this.layer.role)} ${ordinal}</h3>
          <govee-info-control label="Drawing help" .text=${instructions}></govee-info-control>
        </div>
        ${this.detail()}
        ${this.choices("Tool", this.tool, ["paint", "erase", "gradient"], tool => {
          this.tool = tool;
          this.anchor = undefined;
        })}
        <div class="tools history">
          <button class="secondary" ?disabled=${this.disabled || !this.past.length} @click=${() => this.history(false)}><span aria-hidden="true">↶</span> Undo</button>
          <button class="secondary" ?disabled=${this.disabled || !this.future.length} @click=${() => this.history(true)}><span aria-hidden="true">↷</span> Redo</button>
          <button class="secondary" ?disabled=${this.disabled || !this.layer.pixels.some(Boolean)}
            @click=${() => this.patch({ pixels: this.layer.pixels.map(() => null) })}><span aria-hidden="true">×</span> Clear</button>
        </div>
        <canvas width=${width * 36} height=${height * 36} tabindex=${this.disabled ? -1 : 0}
          role="application" aria-label=${`Drawing grid, ${width} columns by ${height} rows`} aria-disabled=${this.disabled}
          aria-describedby="instructions position" @pointerdown=${this.begin} @pointermove=${this.move} @pointerup=${this.finish}
          @pointercancel=${this.finish} @lostpointercapture=${this.finish} @keydown=${this.key}
          @focus=${() => this.requestUpdate()} @blur=${() => this.requestUpdate()}></canvas>
        <span id="position" role="status">Column ${this.cursor % width + 1}, row ${Math.floor(this.cursor / width) + 1} ·
          ${pixel ? rgbToHex(pixel) : "Empty"}${this.anchor === undefined ? nothing : " · Choose end point"}</span>
        <span id="instructions" hidden>${instructions}</span>
        ${this.content.layers.some(layer => !layer.pixels.some(Boolean))
          ? html`<span role="alert">Paint at least one cell in each layer before saving.</span>` : nothing}
        ${this.tool === "erase" ? nothing : this.colour(this.tool === "gradient" ? "Start colour" : "Brush colour", this.ink, ink => this.ink = ink)}
        ${this.tool === "gradient" ? this.colour("End colour", this.stop, stop => this.stop = stop) : nothing}
      </section>
      <section class="card stack">
        ${this.slider("Brightness", this.content.brightness, brightness => this.commit({ brightness }))}
        ${this.colour("Background", this.content.background, background => this.commit({ background }))}
      </section>`;
  }

  static override styles = [advancedEffectEditorStyles, css`
    :host, .stack { display: grid; grid-template-columns: minmax(0, 1fr); gap: var(--studio-section-gap); }
    .tools { display: flex; align-items: center; gap: var(--studio-compact-gap); flex-wrap: wrap; }
    .history button { padding-inline: var(--studio-compact-gap); }
    .history button:last-child { margin-inline-start: auto; }
    .history span { font-size: 1.25em; }
    canvas { width: 100%; height: auto; background: var(--studio-muted); touch-action: none; cursor: crosshair; }
    canvas:focus-visible { outline: 3px solid var(--studio-blue); outline-offset: 2px; }
    canvas[aria-disabled="true"] { cursor: default; touch-action: auto; }
    [role="alert"] { color: var(--studio-danger); }
  `];
}

if (!customElements.get("govee-drawing-editor")) customElements.define("govee-drawing-editor", DrawingEditor);
