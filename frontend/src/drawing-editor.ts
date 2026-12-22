import { css, html, LitElement, nothing, type PropertyValues } from "lit";
import { property, state } from "lit/decorators.js";
import { advancedEffectEditorStyles } from "./advanced-effect-editor-styles";
import { bulbStyles } from "./bulb-styles";
import {
  actions, adjacentDuration, banks, blankDrawing, capacity, composition, durationAt, durationPosition, editable, paintLine, reorder, retarget,
  rowOffset, type DrawingCatalogue, type DrawingContent, type DrawingLayer, type Role,
} from "./drawing-model";
import "./reorderable-strip";
import "./single-colour-field";
import "./segmented-control";
import "./slider-control";
import type { RGB } from "./types";
import { clamp, rgbToHex } from "./ui-utils";

export { decodeDrawing, decodeDrawingCatalogue, type DrawingContent, type DrawingCatalogue } from "./drawing-model";

type Change = (content: DrawingContent) => void;
type Snapshot = { content: DrawingContent; selected: number };
type Tool = "paint" | "erase" | "gradient";
export const undoIcon = html`<svg aria-hidden="true" viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="2">
  <path d="M9 4 3 10l6 6M4 10h10a7 7 0 0 1 7 7v3"></path>
</svg>`;
const tools = [
  ["paint", "Paint", "M9 14 19 3a2 2 0 0 1 3 3L11 16M9 14c-5-2-4 5-7 6 5 2 10 0 9-4Z"],
  ["gradient", "Gradient", "M3 4h18v16H3ZM6 5v14M8 5v14M11 5v14M15 5v14"],
  ["erase", "Erase", "M3 14 14 3l7 7-10 11H9Zm5-5 7 7M10 21h11"],
] as const;
const layerName = (role: Role) => role === "overlay" ? "layer" : role;
const actionNames: Record<number, string> = {
  0: "Flash", 1: "Up", 2: "Down", 3: "Left", 4: "Right", 5: "Upper left", 6: "Upper right", 7: "Lower left", 8: "Lower right", 9: "Clockwise", 10: "Anticlockwise", 11: "None",
};

export function renderDrawing(content: DrawingContent, catalogue: DrawingCatalogue, disabled: boolean, change: Change) {
  return html`<govee-drawing-editor .content=${content} .catalogue=${catalogue} .disabled=${disabled}
    .change=${change}></govee-drawing-editor>`;
}

class DrawingEditor extends LitElement {
  @property({ attribute: false }) content!: DrawingContent;
  @property({ attribute: false }) catalogue!: DrawingCatalogue;
  @property({ attribute: false }) change!: Change;
  @property({ type: Boolean }) disabled = false;
  @state() private selected = 0;
  @state() private previewFrame?: number;
  @state() private pendingDuration?: { shared: boolean; value: number };
  @state() private defaultDuration?: number;
  private timer?: number;
  @state() private targetWarning = "";
  @state() private tool: Tool = "paint";
  @state() private ink: RGB = [255, 0, 0];
  @state() private stop: RGB = [0, 0, 255];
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
        this.defaultDuration = undefined;
        this.select(0);
        this.tool = "paint";
        this.ink = [255, 0, 0];
        this.stop = [0, 0, 255];
      }
      this.emitted = undefined;
    }
    if (changed.has("content") || changed.has("disabled")) {
      this.stroke = undefined;
    }
  }

  private select(index: number) {
    this.stopPreview();
    this.pendingDuration = undefined;
    this.selected = index;
    this.targetWarning = "";
    this.stroke = undefined;
  }

  override disconnectedCallback() {
    this.stopPreview();
    super.disconnectedCallback();
  }

  private stopPreview() {
    window.clearTimeout(this.timer);
    this.previewFrame = undefined;
  }

  private play(index = 0) {
    this.previewFrame = index;
    const { layers } = this.content;
    this.timer = window.setTimeout(() => this.play((index + 1) % layers.length), layers[index].duration);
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
    const y = clamp(Math.floor((event.clientY - bounds.top) * height / bounds.height), 0, height - 1);
    const offset = rowOffset(width, y);
    const x = Math.floor((event.clientX - bounds.left) * width / bounds.width - offset);
    if (offset && (x < 0 || x >= 5)) return -1;
    return y * width + clamp(x, 0, width - 1);
  }

  private begin(event: PointerEvent) {
    if (this.disabled || this.previewFrame !== undefined || this.stroke || event.button !== 0) return;
    const start = this.point(event);
    if (!editable(this.layer.target, start, this.catalogue.width)) return;
    const canvas = event.currentTarget as HTMLCanvasElement;
    canvas.setPointerCapture(event.pointerId);
    this.stroke = { pointer: event.pointerId, start, last: start, pixels: this.draw(start, start) };
  }

  private move(event: PointerEvent) {
    const stroke = this.stroke;
    if (!stroke || stroke.pointer !== event.pointerId) return;
    const last = this.point(event);
    if (last === stroke.last || !editable(this.layer.target, last, this.catalogue.width)) return;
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

  protected override updated() {
    const canvas = this.renderRoot.querySelector("canvas");
    const context = canvas?.getContext("2d");
    if (!context || !canvas) return;
    const { width } = this.catalogue;
    const size = canvas.width / width;
    const { layers, mode, background } = this.content;
    const playing = this.previewFrame !== undefined;
    const displayed = layers[this.previewFrame ?? this.selected];
    const pixels = this.stroke?.pixels ?? displayed.pixels;
    const others = mode === "overlay" ? layers.filter((_, i) => i !== this.selected).reverse() : [];
    context.clearRect(0, 0, canvas.width, canvas.height);
    pixels.forEach((pixel, index) => {
      if (!editable(displayed.target, index, width)) return;
      const x = (index % width + rowOffset(width, Math.floor(index / width))) * size;
      const y = Math.floor(index / width) * size;
      const behind = pixel ? null : others.find(layer => layer.pixels[index])?.pixels[index];
      context.fillStyle = rgbToHex(pixel ?? behind ?? background);
      context.globalAlpha = behind ? 0.45 : 1;
      if (this.catalogue.format === "bulb") {
        context.beginPath();
        context.arc(x + size / 2, y + size / 2, size * 0.45, 0, Math.PI * 2);
        context.fill();
        context.strokeStyle = "#ffffff55";
        context.stroke();
      } else {
        context.fillRect(x + 1, y + 1, size - 2, size - 2);
      }
      context.globalAlpha = 1;
      if (!pixel && !playing) {
        context.fillStyle = "#8888";
        context.fillRect(x + size / 2 - 2, y + size / 2 - 2, 4, 4);
      }
    });
  }

  private colour(label: string, colour: RGB, update: (value: RGB) => void) {
    return html`<govee-single-colour-field .label=${label} .colour=${colour} .disabled=${this.disabled}
      @colour-changed=${({ detail }: CustomEvent<{ colour: RGB }>) => update(detail.colour)}></govee-single-colour-field>`;
  }

  private choices<T extends string>(label: string, value: T, values: T[], update: (value: T) => void, disabled = false) {
    const options = values.map(value => ({
      value, label: value === "overlay" ? (label === "Mode" ? "Canvas" : "Layer") : value[0].toUpperCase() + value.slice(1),
    }));
    return html`<govee-segmented-control .label=${label} .value=${value} .options=${options} .disabled=${this.disabled || disabled}
      @value-changed=${({ detail }: CustomEvent<{ value: T }>) => update(detail.value)}></govee-segmented-control>`;
  }

  private slider(label: string, value: number, update: (value: number) => void, min = 1, max = 100, step = 1) {
    return html`<govee-slider-control .label=${label} .value=${value} .minimum=${min} .maximum=${max} .step=${step}
      .disabled=${this.disabled}
      @value-changed=${({ detail }: CustomEvent<{ value: number; interaction: string }>) => {
        if (detail.interaction === "committed") update(detail.value);
      }}></govee-slider-control>`;
  }

  private bank(role: Role) {
    const name = layerName(role);
    const playing = this.previewFrame !== undefined;
    const { layers } = this.content;
    const indices = layers.flatMap((layer, i) => layer.role === role ? [i] : []);
    const items = indices.map((index, i) => ({
      key: `${role}-${i}`, label: `${i + 1}`, ariaLabel: `${name} ${i + 1}`, disabled: this.disabled,
      ariaDescription: `${index === this.selected ? "Selected. " : ""}${this.motion(layers[index])}${role === "frame" ? `, ${layers[index].duration / 1000} s` : ""}`,
    }));
    return html`<div class="parameter-group">
      <span class="parameter-label">${name[0].toUpperCase() + name.slice(1)}s</span>
      <govee-reorderable-strip class="layer-strip" itemRole="tab" .items=${items} .activeIndex=${indices.indexOf(this.selected)}
        .separateActions=${role === this.layer.role}
        .ariaLabel=${role === "overlay" ? "Layers" : `${role} layers`} .addLabel=${`Add ${name}`} .addDisabled=${this.disabled}
        .addHidden=${capacity(role, layers, this.catalogue) <= 0} .reorderDisabled=${this.disabled}
        @item-selected=${({ detail }: CustomEvent<{ index: number }>) => this.select(indices[detail.index])}
        @item-added=${() => {
          const layer = blankDrawing(this.catalogue).layers[0];
          if (role === "frame") layer.duration = this.frameDefault;
          this.commit({ layers: [...layers, { ...layer, role }] }, layers.length);
        }}
        @items-reordered=${({ detail }: CustomEvent<{ from: number; to: number }>) =>
          this.commit({ layers: reorder(layers, indices[detail.from], detail.to) }, indices[detail.to])}>
        ${this.content.mode === "animation" ? html`
          <button slot="actions" class="compact-action" title=${playing ? "Stop" : "Play"} aria-label=${playing ? "Stop" : "Play"}
            ?disabled=${layers.length < 2} @click=${() => playing ? this.stopPreview() : this.play()}>
            <svg viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d=${playing ? "M5 5h14v14H5Z" : "M6 4v16l14-8Z"}></path></svg>
          </button>` : nothing}
        ${role === this.layer.role ? html`
          <button slot="actions" class="compact-action" title="Duplicate ${name}" aria-label="Duplicate ${name}"
            ?disabled=${this.disabled || capacity(role, layers, this.catalogue) <= 0}
            @click=${() => {
              const next = layers.slice();
              next.splice(this.selected + 1, 0, structuredClone(this.layer));
              this.commit({ layers: next }, this.selected + 1);
            }}>⧉</button>
          <button slot="actions" class="compact-action danger-action" title="Remove ${name}" aria-label="Remove ${name}"
            ?disabled=${this.disabled || layers.length === 1}
            @click=${() => this.commit({ layers: layers.filter((_, i) => i !== this.selected) }, Math.min(this.selected, layers.length - 2))}>×</button>
        ` : nothing}
      </govee-reorderable-strip>
      ${role === "frame" ? this.timing(true) : nothing}
    </div>`;
  }

  private modeChoice() {
    const { layers, mode } = this.content;
    const locked = layers.length > this.catalogue.max_layers || [9, 10].includes(this.layer.action);
    return this.choices("Mode", mode, ["curtain", "bulb"].includes(this.catalogue.format) ? ["overlay", "animation"] : ["overlay", "animation", "mixed"],
      mode => this.commit(composition(this.content, mode, this.catalogue)), locked);
  }

  private settings(mode: boolean) {
    return html`
      <section class="card stack">
        ${mode ? this.modeChoice() : nothing}
        ${this.colour("Background", this.content.background, background => this.commit({ background }))}
        ${this.slider("Brightness", this.content.brightness, brightness => this.commit({ brightness }))}
      </section>`;
  }

  private composition(withMode: boolean) {
    const rotating = [9, 10].includes(this.layer.action);
    const { layers, mode } = this.content;
    const roles = banks(mode, this.raster);
    const full = layers.length > this.catalogue.max_layers;
    return html`
      <section class="card stack ${withMode ? "arrangement" : ""}">
        ${withMode ? this.modeChoice() : nothing}
        ${full ? html`<span class="muted">Reduce to ${this.catalogue.max_layers} layers to change mode.</span>` : nothing}
        ${rotating ? html`<p class="muted">Choose a non-rotating effect to add layers or frames.</p>` : roles.map(role => this.bank(role))}
      </section>`;
  }

  private motion(layer: DrawingLayer) {
    return this.catalogue.format === "curtain" && !layer.speed ? "Still" : actionNames[layer.action];
  }

  private get frameDefault() {
    return this.defaultDuration ?? this.catalogue.content.layers[0].duration;
  }

  private timing(shared = false) {
    const { layers } = this.content;
    const label = shared ? "Default frame duration (secs)" : "Frame duration (secs)";
    const duration = shared ? this.frameDefault : this.layer.duration;
    const shown = this.pendingDuration?.shared === shared ? this.pendingDuration.value : duration;
    const maximum = this.catalogue.duration_max;
    const commit = (next: number) => {
      this.pendingDuration = undefined;
      if (shared) this.defaultDuration = next;
      else this.patch({ duration: next });
    };
    return html`
      <div class="timing">
        <govee-slider-control .label=${label} .minimum=${0} .maximum=${100} .step=${0.01}
          .value=${durationPosition(duration, maximum)} .disabled=${this.disabled}
          .valueText=${`${shown / 1000} s`}
          @keydown=${(event: KeyboardEvent) => {
            const increase = event.key === "ArrowRight" || event.key === "ArrowUp";
            if (!increase && event.key !== "ArrowLeft" && event.key !== "ArrowDown") return;
            event.preventDefault();
            commit(adjacentDuration(duration, increase, maximum));
          }}
          @value-changed=${({ detail }: CustomEvent<{ value: number; interaction: string }>) => {
            const next = durationAt(detail.value, maximum);
            if (detail.interaction === "changing") this.pendingDuration = { shared, value: next };
            else commit(next);
          }}></govee-slider-control>
        ${shared ? html`<button class="paint-off" ?disabled=${this.disabled || !layers.some(layer => layer.role === "frame" && layer.duration !== duration)}
          @click=${() => this.commit({ layers: layers.map(layer => layer.role === "frame" ? { ...layer, duration } : layer) })}>
          Apply to all frames
        </button>` : nothing}
      </div>`;
  }

  private detail() {
    const { target, role, priority, speed, action } = this.layer;
    const curtain = this.catalogue.format === "curtain";
    const still = curtain && speed === 0;
    const { mode, layers } = this.content;
    const coordinates = this.catalogue.format === "coordinates";
    const roles = banks(mode, this.raster).filter(bank => bank === role || capacity(bank, layers, this.catalogue) > 0 || !this.raster);
    return html`<div class="stack">
      ${mode === "mixed" ? this.choices("Bank", role, roles, role => this.patch({ role, priority: 1 })) : nothing}
      ${this.raster ? this.choices("Target", target, ["all", "lamp", "base"], target => {
        const next = retarget(this.layer, target);
        if (!next) {
          this.targetWarning = `Erase the painted cells on the ${target === "base" ? "lamp" : "base"} before changing the target to ${target}.`;
          return;
        }
        this.targetWarning = "";
        this.patch(next);
      }) : nothing}
      ${this.targetWarning ? html`<span role="alert">${this.targetWarning}</span>` : nothing}
      <label class="field"><span class="parameter-label">Effect</span>
        <select ?disabled=${this.disabled} @change=${(event: Event) => {
          const value = (event.target as HTMLSelectElement).value;
          this.patch(value === "still" ? { speed: 0 } : { action: Number(value), speed: still ? 50 : speed });
        }}>
          ${curtain ? html`<option value="still" .selected=${still}>Still</option>` : nothing}
          ${actions(target, this.raster, coordinates && mode === "overlay" && layers.length === 1)
            .filter(id => this.catalogue.format !== "bulb" || id <= 6)
            .map(id => html`<option value=${id} .selected=${!still && action === id}>${actionNames[id]}</option>`)}
        </select>
      </label>
      ${still ? nothing : this.slider("Effect Speed", speed, speed => this.patch({ speed }), this.raster ? 0 : 1)}
      ${role === "frame" ? this.timing() : nothing}
      ${!this.raster && mode === "mixed" && role === "overlay"
        ? this.slider("Priority", priority, priority => this.patch({ priority }), 1, 3) : nothing}
    </div>`;
  }

  private drawingTools() {
    const playing = this.previewFrame !== undefined;
    return html`<section class="card stack">
        <div class="parameter-options toolbar" role="group" aria-label="Drawing tools">
          ${tools.map(([tool, label, path]) => html`
            <button type="button" aria-pressed=${this.tool === tool} ?disabled=${this.disabled || playing} @click=${() => this.tool = tool}>
              <svg viewBox="0 0 24 24" aria-hidden="true"><path d=${path}></path></svg>${label}
            </button>`)}
          <button ?disabled=${this.disabled || !this.past.length} @click=${() => this.history(false)}>${undoIcon}Undo</button>
          <button class="redo" ?disabled=${this.disabled || !this.future.length} @click=${() => this.history(true)}>${undoIcon}Redo</button>
          <button ?disabled=${this.disabled || playing || !this.layer.pixels.some(Boolean)}
            title="Clear this ${layerName(this.layer.role)}" @click=${() => this.patch({ pixels: this.layer.pixels.map(() => null) })}>
            <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 6h18M9 6V3h6v3M6 6l1 15h10l1-15M10 10v7m4-7v7"></path></svg>Clear ${layerName(this.layer.role)}</button>
        </div>
        ${this.tool === "erase" ? nothing : this.colour(this.tool === "gradient" ? "Start colour" : "Brush colour", this.ink, ink => this.ink = ink)}
        ${this.tool === "gradient" ? this.colour("End colour", this.stop, stop => this.stop = stop) : nothing}
        ${this.detail()}
      </section>`;
  }

  protected override render() {
    const { width, height } = this.catalogue;
    const bulb = this.catalogue.format === "bulb";
    const workspace = html`
      <div class="workspace ${bulb ? "bulb" : ""}">
        ${bulb ? nothing : this.drawingTools()}
        <section class="card">
          <div class=${bulb ? "globe" : ""}>
          <canvas width=${width * 36} height=${height * 36} aria-label="Drawing grid" aria-disabled=${this.disabled || this.previewFrame !== undefined}
            @pointerdown=${this.begin} @pointermove=${this.move} @pointerup=${this.finish}
            @pointercancel=${this.finish} @lostpointercapture=${this.finish}></canvas>
          </div>
        </section>
        ${bulb ? this.drawingTools() : nothing}
      </div>`;
    return bulb ? html`${this.composition(true)}${workspace}${this.settings(false)}`
      : html`${this.settings(true)}${this.composition(false)}${workspace}`;
  }

  static override styles = [advancedEffectEditorStyles, bulbStyles, css`
    :host { container: drawing / inline-size; }
    :host, .workspace, .stack { display: grid; grid-template-columns: minmax(0, 1fr); gap: var(--studio-section-gap); align-items: start; }
    .workspace > .stack { container-type: inline-size; }
    .globe { width: min(100%, 420px); margin: 12% auto 0; }
    .globe canvas { background: transparent; }
    @container drawing (min-width: 720px) {
      .workspace, .arrangement { grid-template-columns: minmax(0, 2fr) minmax(0, 3fr); }
    }
    .stack .field { margin-top: 0; }
    .timing { display: grid; gap: var(--studio-control-gap); }
    .timing button { justify-self: end; }
    .toolbar { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); }
    @container (min-width: 560px) { .toolbar { grid-template-columns: repeat(6, minmax(0, 1fr)); } }
    .parameter-options button { display: grid; justify-items: center; gap: var(--studio-tight-gap); padding: var(--studio-tight-gap); }
    svg { width: var(--studio-icon-size); height: var(--studio-icon-size); fill: none; stroke: currentColor; stroke-width: 1.75; stroke-linejoin: round; }
    .redo svg { transform: scaleX(-1); }
    canvas { width: 100%; height: auto; background: var(--studio-muted); touch-action: none; cursor: crosshair; }
    canvas[aria-disabled="true"] { cursor: default; touch-action: auto; }
    [role="alert"] { color: var(--studio-danger); }
  `];
}

if (!customElements.get("govee-drawing-editor")) customElements.define("govee-drawing-editor", DrawingEditor);
