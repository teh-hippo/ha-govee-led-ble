import { css, html, LitElement, nothing, type PropertyValues } from "lit";
import { property, state } from "lit/decorators.js";
import { advancedEffectEditorStyles } from "./advanced-effect-editor-styles";
import { bulbStyles } from "./bulb-styles";
import {
  actions, banks, blankDrawing, capacity, composition, durationScale, editable, movingAs, paintLine, reorder, retarget,
  allowedText, fillGradient, ordered, picturePixels, rowOffset, rowWidth, textLayer, type DrawingCatalogue, type DrawingContent, type DrawingLayer,
  type Picture, type Role,
} from "./drawing-model";
import { areaAt } from "./drawing-gradient";
import { DEFAULT_CROP, type GifCrop } from "./gif-model";
import "./palette-editor";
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
  @state() private ink!: RGB;
  @state() private stops!: RGB[];
  @state() private direction!: string;
  @state() private gradientWarning = "";
  @state() private picture?: { source: Picture; crop: GifCrop; pixels: string };
  @state() private pictureError = "";
  @state() private stroke?: { pointer: number; start: number; last: number; pixels: DrawingLayer["pixels"] };
  @state() private applyToAll = false;
  private past: Snapshot[] = [];
  private future: Snapshot[] = [];
  private emitted?: DrawingContent;

  private get layer() { return this.content.layers[this.selected]; }

  protected override willUpdate(changed: PropertyValues) {
    if (changed.has("content") && this.content !== this.emitted) {
      // The parent echoes a clone once. A subsequent equal draft is a new selection.
      if (!this.emitted || JSON.stringify(this.content) !== JSON.stringify(this.emitted)) {
        this.past = [];
        this.future = [];
        this.defaultDuration = undefined;
        this.select(0);
        this.tool = "paint";
        this.applyToAll = false;
        this.ink = [...this.catalogue.ink];
        this.stops = this.catalogue.gradient.colours.map(colour => [...colour]);
        this.direction = this.catalogue.gradient.areas[0].directions[0].label;
        this.gradientWarning = "";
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
    this.pictureError = "";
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
    const changed = layers[this.selected] = { ...this.layer, ...patch };
    const copied = this.applyToAll && ["speed", "action", "duration"].some(key => key in patch);
    this.commit({ layers: copied ? layers.map(layer => movingAs(layer, changed, this.catalogue)) : layers });
  }

  private showPicture(source: Picture, crop: GifCrop) {
    const pixels = picturePixels(source, this.catalogue, this.layer.target, crop);
    this.picture = { source, crop, pixels: JSON.stringify(pixels) };
    this.patch({ pixels });
  }

  private async importPicture(event: Event) {
    const input = event.target as HTMLInputElement;
    const file = input.files?.[0];
    input.value = "";
    if (!file) return;
    const selected = this.selected;
    try {
      const image = await createImageBitmap(file);
      const canvas = Object.assign(document.createElement("canvas"), { width: image.width, height: image.height }).getContext("2d")!;
      canvas.drawImage(image, 0, 0);
      const { data } = canvas.getImageData(0, 0, image.width, image.height);
      const source = { width: image.width, height: image.height, rgba: data };
      image.close();
      if (this.selected !== selected || this.layer.text) return;
      this.pictureError = "";
      this.showPicture(source, DEFAULT_CROP);
    } catch {
      this.pictureError = "This file is not a picture Studio can read.";
    }
  }

  private pictureTools() {
    // The crop stays adjustable while the layer still holds what the picture made.
    const picture = this.picture?.pixels === JSON.stringify(this.layer.pixels) ? this.picture : undefined;
    const slider = (field: keyof GifCrop, label: string, minimum: number) => this.slider(label, picture!.crop[field],
      value => this.showPicture(picture!.source, { ...picture!.crop, [field]: value }), minimum);
    return html`
      <label class="field"><span class="parameter-label">Picture file</span>
        <input type="file" accept="image/png,image/jpeg,image/webp,image/bmp" ?disabled=${this.disabled || this.previewFrame !== undefined}
          @change=${this.importPicture}>
      </label>
      ${this.pictureError ? html`<span role="alert">${this.pictureError}</span>` : nothing}
      ${picture ? [slider("zoom", "Picture zoom", 10), slider("x", "Picture horizontal position", 0), slider("y", "Picture vertical position", 0)] : nothing}`;
  }

  private draw(from: number, to: number, pixels = this.layer.pixels) {
    const layer = { ...this.layer, pixels };
    if (this.tool !== "gradient") return paintLine(layer, this.catalogue, from, to, this.tool === "erase" ? null : this.ink);
    const area = areaAt(this.catalogue.gradient, this.catalogue.width, from)!;
    return fillGradient(layer, this.catalogue, area, this.direction, this.stops, from, to);
  }

  private refusesGradient(start: number) {
    const offered = areaAt(this.catalogue.gradient, this.catalogue.width, start)!.directions.map(direction => direction.label);
    this.gradientWarning = offered.includes(this.direction) ? "" : `These cells offer ${offered.join(", ")} only.`;
    return this.gradientWarning !== "";
  }

  private gradientTools() {
    const { fewest, most, areas } = this.catalogue.gradient;
    const directions = areas.flatMap(area => area.directions);
    const options = [...new Set(directions.map(direction => direction.label))].map(label => ({ value: label, label }));
    const smallest = areas[0].smallest;
    const line = directions.find(direction => direction.label === this.direction)?.shape === "along_line";
    const hint = line ? "Drag from the first colour to the last." : smallest
      ? `Drag over the cells to fill${smallest.some(side => side > 1) ? `, at least ${smallest[0]} by ${smallest[1]}` : ""}.`
      : "Click the drawing to fill it.";
    return html`
      <govee-palette-editor .palette=${this.stops} .minColours=${fewest} .maxColours=${most} .disabled=${this.disabled}
        @palette-changed=${({ detail }: CustomEvent<{ palette: RGB[] }>) => this.stops = detail.palette}></govee-palette-editor>
      <govee-segmented-control label="Direction" .value=${this.direction} .options=${options} .disabled=${this.disabled}
        @value-changed=${({ detail }: CustomEvent<{ value: string }>) => { this.direction = detail.value; this.gradientWarning = ""; }}>
      </govee-segmented-control>
      <p class="muted">${hint}</p>
      ${this.gradientWarning ? html`<span role="alert">${this.gradientWarning}</span>` : nothing}`;
  }

  private point(event: PointerEvent) {
    const bounds = (event.currentTarget as HTMLCanvasElement).getBoundingClientRect();
    const { width, height } = this.catalogue;
    const y = clamp(Math.floor((event.clientY - bounds.top) * height / bounds.height), 0, height - 1);
    const offset = rowOffset(this.catalogue, y);
    const x = Math.floor((event.clientX - bounds.left) * width / bounds.width - offset);
    if (offset && (x < 0 || x >= rowWidth(this.catalogue, y))) return -1;
    return y * width + clamp(x, 0, width - 1);
  }

  private begin(event: PointerEvent) {
    if (this.disabled || this.layer.text || this.previewFrame !== undefined || this.stroke || event.button !== 0) return;
    const start = this.point(event);
    if (!editable(this.layer.target, start, this.catalogue)) return;
    if (this.tool === "gradient" && this.refusesGradient(start)) return;
    const canvas = event.currentTarget as HTMLCanvasElement;
    canvas.setPointerCapture(event.pointerId);
    this.stroke = { pointer: event.pointerId, start, last: start, pixels: this.draw(start, start) };
  }

  private move(event: PointerEvent) {
    const stroke = this.stroke;
    if (!stroke || stroke.pointer !== event.pointerId) return;
    const last = this.point(event);
    if (last === stroke.last || !editable(this.layer.target, last, this.catalogue)) return;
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
    Array.from({ length: width * this.catalogue.height }, (_, index) => pixels[index] ?? null).forEach((pixel, index) => {
      if (!editable(displayed.target, index, this.catalogue)) return;
      const x = (index % width + rowOffset(this.catalogue, Math.floor(index / width))) * size;
      const y = Math.floor(index / width) * size;
      const behind = pixel ? null : others.find(layer => layer.pixels[index])?.pixels[index];
      context.fillStyle = rgbToHex(pixel ?? behind ?? background);
      context.globalAlpha = behind ? 0.45 : 1;
      if (this.catalogue.cells !== null) {
        context.beginPath();
        context.arc(x + size / 2, y + size / 2, size * 0.45, 0, Math.PI * 2);
        context.fill();
        context.strokeStyle = "#ffffff55";
        context.stroke();
      } else {
        context.fillRect(x + 1, y + 1, size - 2, size - 2);
      }
      context.globalAlpha = 1;
      if (!pixel && !playing && !displayed.text) {
        context.fillStyle = "#8888";
        context.fillRect(x + size / 2 - 2, y + size / 2 - 2, 4, 4);
      }
    });
  }

  private colour(label: string, colour: RGB, update: (value: RGB) => void) {
    return html`<govee-single-colour-field .label=${label} .colour=${colour} .disabled=${this.disabled}
      @colour-changed=${({ detail }: CustomEvent<{ colour: RGB }>) => update(detail.colour)}></govee-single-colour-field>`;
  }

  private choices<T extends string>(label: string, value: T, values: T[], names: Record<string, string>, update: (value: T) => void, disabled = false) {
    const options = values.map(value => ({ value, label: names[value] }));
    return html`<govee-segmented-control .label=${label} .value=${value} .options=${options} .disabled=${this.disabled || disabled}
      @value-changed=${({ detail }: CustomEvent<{ value: T }>) => update(detail.value)}></govee-segmented-control>`;
  }

  private slider(label: string, value: number, update: (value: number) => void, min: number, max = 100, step = 1) {
    return html`<govee-slider-control .label=${label} .value=${value} .minimum=${min} .maximum=${max} .step=${step}
      .disabled=${this.disabled}
      @value-changed=${({ detail }: CustomEvent<{ value: number; interaction: string }>) => {
        if (detail.interaction === "committed") update(detail.value);
      }}></govee-slider-control>`;
  }

  private bank(role: Role) {
    const title = this.catalogue.role_names[role];
    const name = title.toLowerCase();
    const playing = this.previewFrame !== undefined;
    const { layers } = this.content;
    const indices = layers.flatMap((layer, i) => layer.role === role ? [i] : []);
    const items = indices.map((index, i) => ({
      key: `${role}-${i}`, label: `${i + 1}`, ariaLabel: `${name} ${i + 1}`, disabled: this.disabled,
      ariaDescription: `${index === this.selected ? "Selected. " : ""}${this.motion(layers[index])}${role === "frame" ? `, ${layers[index].duration / 1000} s` : ""}`,
    }));
    return html`<div class="parameter-group">
      <span class="parameter-label">${title}s</span>
      <govee-reorderable-strip class="layer-strip" itemRole="tab" .items=${items} .activeIndex=${indices.indexOf(this.selected)}
        .separateActions=${role === this.layer.role}
        .ariaLabel=${role === "overlay" ? `${title}s` : `${name} layers`} .addLabel=${`Add ${name}`} .addDisabled=${this.disabled}
        .addHidden=${capacity(role, layers, this.catalogue) <= 0} .reorderDisabled=${this.disabled}
        @item-selected=${({ detail }: CustomEvent<{ index: number }>) => this.select(indices[detail.index])}
        @item-added=${() => {
          const layer = blankDrawing(this.catalogue).layers[0];
          if (role === "frame") layer.duration = this.frameDefault;
          const next = this.applyToAll
            ? movingAs(layer, [...layers].reverse().find(other => !other.text) ?? layers[0], this.catalogue) : layer;
          this.commit({ layers: [...layers, { ...next, role }] }, layers.length);
        }}
        @items-reordered=${({ detail }: CustomEvent<{ from: number; to: number }>) =>
          this.commit({ layers: reorder(layers, indices[detail.from], detail.to) }, indices[detail.to])}>
        ${this.content.mode === "animation" ? html`
          <button slot="actions" class="compact-action" title=${playing ? "Stop" : "Play"} aria-label=${playing ? "Stop" : "Play"}
            ?disabled=${layers.length < 2} @click=${() => playing ? this.stopPreview() : this.play()}>
            <svg viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d=${playing ? "M5 5h14v14H5Z" : "M6 4v16l14-8Z"}></path></svg>
          </button>` : nothing}
        ${this.catalogue.text && role === this.layer.role ? html`
          <button slot="actions" class="compact-action" title="Add text ${name}" aria-label="Add text ${name}"
            ?disabled=${this.disabled || capacity(role, layers, this.catalogue) <= 0}
            @click=${() => this.commit({ layers: [...layers, textLayer(this.layer, this.catalogue.text!)] }, layers.length)}>T</button>
        ` : nothing}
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

  private settings() {
    const { layers, mode } = this.content;
    const locked = layers.length > this.catalogue.max_layers || this.catalogue.single_actions.includes(this.layer.action);
    return html`
      <section class="card stack">
        ${this.choices("Mode", mode, this.catalogue.modes, this.catalogue.mode_names,
          mode => this.commit(composition(this.content, mode, this.catalogue)), locked)}
        ${this.colour("Background", this.content.background, background => this.commit({ background }))}
        ${this.slider("Brightness", this.content.brightness, brightness => this.commit({ brightness }), this.catalogue.brightness_min, this.catalogue.brightness_max)}
      </section>`;
  }

  private composition() {
    const single = this.catalogue.single_actions.includes(this.layer.action);
    const { layers, mode } = this.content;
    const roles = banks(mode, this.catalogue);
    const full = layers.length > this.catalogue.max_layers;
    return html`
      <section class="card stack">
        ${full ? html`<span class="muted">Reduce to ${this.catalogue.max_layers} layers to change mode.</span>` : nothing}
        ${single ? html`<p class="muted">${this.actionName(this.layer.action)} uses one layer. Choose another effect to add layers or frames.</p>` : roles.map(role => this.bank(role))}
      </section>`;
  }

  private motion(layer: DrawingLayer) {
    return this.catalogue.moving_speed !== null && !layer.speed ? "Still" : this.actionName(layer.action);
  }

  private actionName(action: number) {
    return this.catalogue.action_names[String(action)];
  }

  private get frameDefault() {
    return this.defaultDuration ?? this.catalogue.content.layers[0].duration;
  }

  private timing(shared = false) {
    const { layers } = this.content;
    const label = shared ? "Default frame duration (secs)" : "Frame duration (secs)";
    const duration = shared ? this.frameDefault : this.layer.duration;
    const shown = this.pendingDuration?.shared === shared ? this.pendingDuration.value : duration;
    const scale = durationScale(this.catalogue);
    const commit = (next: number) => {
      this.pendingDuration = undefined;
      if (shared) this.defaultDuration = next;
      else this.patch({ duration: next });
    };
    return html`
      <div class="timing">
        <govee-slider-control .label=${label} .minimum=${0} .maximum=${scale.maximum} .step=${scale.step}
          .value=${scale.position(duration)} .disabled=${this.disabled}
          .valueText=${`${shown / 1000} s`}
          @keydown=${(event: KeyboardEvent) => {
            const increase = event.key === "ArrowRight" || event.key === "ArrowUp";
            if (!increase && event.key !== "ArrowLeft" && event.key !== "ArrowDown") return;
            event.preventDefault();
            commit(scale.adjacent(duration, increase));
          }}
          @value-changed=${({ detail }: CustomEvent<{ value: number; interaction: string }>) => {
            const next = scale.at(detail.value);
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
    const { target, role, priority, speed, action, brightness, text } = this.layer;
    const { moving_speed: moving, layer_brightness: levels } = this.catalogue;
    const still = moving !== null && speed === 0;
    const shared = !Object.keys(this.catalogue.roles).length;
    const targets = Object.keys(this.catalogue.actions) as DrawingLayer["target"][];
    const { mode, layers } = this.content;
    const roles = banks(mode, this.catalogue).filter(bank => bank === role || capacity(bank, layers, this.catalogue) > 0 || shared);
    return html`<div class="stack">
      ${mode === "mixed" ? this.choices("Bank", role, roles, this.catalogue.role_names, role => this.patch({ role, priority: 1 })) : nothing}
      ${targets.length > 1 ? this.choices("Target", target, targets, this.catalogue.target_names, target => {
        const next = retarget(this.layer, target, this.catalogue);
        if (!next) {
          this.targetWarning = `Erase the painted cells outside the ${this.catalogue.target_names[target]} before changing the target to it.`;
          return;
        }
        this.targetWarning = "";
        this.patch(next);
      }) : nothing}
      ${this.targetWarning ? html`<span role="alert">${this.targetWarning}</span>` : nothing}
      <label class="field"><span class="parameter-label">Effect</span>
        <select ?disabled=${this.disabled} @change=${(event: Event) => {
          const value = (event.target as HTMLSelectElement).value;
          this.patch(value === "still" ? { speed: 0 } : { action: Number(value), speed: still ? moving : speed });
        }}>
          ${moving !== null ? html`<option value="still" .selected=${still}>Still</option>` : nothing}
          ${!still && !text && !this.catalogue.actions[target].includes(action)
            ? html`<option value="" disabled hidden .selected=${true}></option>` : nothing}
          ${(text ? this.catalogue.text!.actions : actions(target, this.catalogue, mode === "overlay" && layers.length === 1))
            .map(id => html`<option value=${id} .selected=${!still && action === id}>${this.actionName(id)}</option>`)}
        </select>
      </label>
      ${still ? nothing : this.slider("Effect Speed", speed, speed => this.patch({ speed }), this.catalogue.speed_min, this.catalogue.speed_max)}
      ${brightness === undefined || !levels ? nothing : this.slider("Layer Brightness", brightness, brightness => this.patch({ brightness }), ...levels)}
      ${role === "frame" ? this.timing() : nothing}
      ${mode === "mixed" && ordered(this.catalogue, mode, role)
        ? this.slider("Priority", priority, priority => this.patch({ priority }), 1, this.catalogue.max_layers) : nothing}
      ${this.catalogue.apply_to_all ? html`<label><input type="checkbox" .checked=${this.applyToAll} ?disabled=${this.disabled}
        @change=${(event: Event) => this.applyToAll = (event.target as HTMLInputElement).checked}>
        Apply speed, effect and duration changes to all layers</label>` : nothing}
    </div>`;
  }

  private historyButtons() {
    return html`
      <button ?disabled=${this.disabled || !this.past.length} @click=${() => this.history(false)}>${undoIcon}Undo</button>
      <button class="redo" ?disabled=${this.disabled || !this.future.length} @click=${() => this.history(true)}>${undoIcon}Redo</button>`;
  }

  private textTools() {
    const text = this.layer.text!;
    const rules = this.catalogue.text!;
    const update = (patch: Partial<typeof text>) => this.patch({ text: { ...text, ...patch } });
    return html`<section class="card stack">
        <div class="parameter-options toolbar" role="group" aria-label="Drawing tools">${this.historyButtons()}</div>
        <label class="field"><span class="parameter-label">Text</span>
          <input type="text" .value=${text.value} maxlength=${rules.max_length} ?disabled=${this.disabled}
            @change=${(event: Event) => {
              const input = event.target as HTMLInputElement;
              input.value = allowedText(input.value, rules);
              update({ value: input.value });
            }}>
        </label>
        <p class="muted">${rules.hint}. The grid does not show the text.</p>
        ${this.colour("Text colour", text.colour, colour => update({ colour }))}
        ${this.choices("Size", text.size, rules.sizes, rules.size_names, size => update({ size }))}
        ${this.choices("Position", text.position, rules.positions, rules.position_names, position => update({ position }))}
        ${this.detail()}
      </section>`;
  }

  private drawingTools() {
    if (this.layer.text) return this.textTools();
    const playing = this.previewFrame !== undefined;
    return html`<section class="card stack">
        <div class="parameter-options toolbar" role="group" aria-label="Drawing tools">
          ${tools.map(([tool, label, path]) => html`
            <button type="button" aria-pressed=${this.tool === tool} ?disabled=${this.disabled || playing} @click=${() => this.tool = tool}>
              <svg viewBox="0 0 24 24" aria-hidden="true"><path d=${path}></path></svg>${label}
            </button>`)}
          ${this.historyButtons()}
          <button ?disabled=${this.disabled || playing || !this.layer.pixels.some(Boolean)}
            title="Clear this ${this.catalogue.role_names[this.layer.role].toLowerCase()}" @click=${() => this.patch({ pixels: this.layer.pixels.map(() => null) })}>
            <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 6h18M9 6V3h6v3M6 6l1 15h10l1-15M10 10v7m4-7v7"></path></svg>Clear ${this.catalogue.role_names[this.layer.role].toLowerCase()}</button>
        </div>
        ${this.tool === "paint" ? this.colour("Brush colour", this.ink, ink => this.ink = ink) : nothing}
        ${this.tool === "gradient" ? this.gradientTools() : nothing}
        ${this.catalogue.pictures ? this.pictureTools() : nothing}
        ${this.detail()}
      </section>`;
  }

  protected override render() {
    const { width, height } = this.catalogue;
    const bulb = this.catalogue.cells !== null;
    return html`
      ${this.settings()}
      ${this.composition()}
      <div class="workspace">
        ${this.drawingTools()}
        <section class="card">
          <div class=${bulb ? "globe" : ""}>
          <canvas width=${width * 36} height=${height * 36} aria-label="Drawing grid" aria-disabled=${this.disabled || !!this.layer.text || this.previewFrame !== undefined}
            @pointerdown=${this.begin} @pointermove=${this.move} @pointerup=${this.finish}
            @pointercancel=${this.finish} @lostpointercapture=${this.finish}></canvas>
          </div>
        </section>
      </div>`;
  }

  static override styles = [advancedEffectEditorStyles, bulbStyles, css`
    :host { container: drawing / inline-size; }
    :host, .workspace, .stack { display: grid; grid-template-columns: minmax(0, 1fr); gap: var(--studio-section-gap); align-items: start; }
    .workspace > .stack { container-type: inline-size; }
    .globe { width: min(100%, 420px); margin: 12% auto 0; }
    .globe canvas { background: transparent; }
    @container drawing (min-width: 720px) {
      .workspace { grid-template-columns: minmax(0, 2fr) minmax(0, 3fr); }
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
