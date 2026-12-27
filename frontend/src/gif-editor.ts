import { css, html, LitElement, nothing, type PropertyValues } from "lit";
import { property, state } from "lit/decorators.js";
import { advancedEffectEditorStyles } from "./advanced-effect-editor-styles";
import {
  cropFrames, decodeGif, DEFAULT_CROP, gifError, MAX_GIF_BYTES, MAX_GIF_FRAMES,
  type DecodedGif, type GifCatalogue, type GifContent, type GifCrop,
} from "./gif-model";
import type { LivePreviewInteraction } from "./live-preview-controller";
import "./slider-control";
import type { SliderControlChange } from "./slider-control";

type Change = (content: GifContent, interaction?: LivePreviewInteraction) => void;

export function renderGif(content: GifContent, catalogue: GifCatalogue, disabled: boolean, change: Change) {
  return html`<govee-gif-editor .content=${content} .catalogue=${catalogue} .disabled=${disabled} .change=${change}></govee-gif-editor>`;
}

class GifEditor extends LitElement {
  @property({ attribute: false }) content!: GifContent;
  @property({ attribute: false }) catalogue!: GifCatalogue;
  @property({ attribute: false }) change!: Change;
  @property({ type: Boolean }) disabled = false;
  @state() private source?: DecodedGif;
  @state() private crop: GifCrop = DEFAULT_CROP;
  @state() private error = "";
  @state() private shown = 0;
  private timer?: number;
  private emitted?: GifContent;

  protected override willUpdate(changed: PropertyValues) {
    if (changed.has("content") && this.content !== this.emitted) {
      if (!this.emitted || JSON.stringify(this.content) !== JSON.stringify(this.emitted)) {
        this.source = undefined;
        this.crop = DEFAULT_CROP;
        this.error = "";
      }
      this.emitted = undefined;
      this.shown = 0;
    }
  }

  protected override updated() {
    this.draw();
    window.clearTimeout(this.timer);
    const frames = this.content.frames;
    if (frames.length > 1) {
      this.timer = window.setTimeout(() => { this.shown = (this.shown + 1) % frames.length; }, Math.max(20, frames[this.shown]?.duration ?? 100));
    }
  }

  override disconnectedCallback() {
    window.clearTimeout(this.timer);
    super.disconnectedCallback();
  }

  private emit(content: GifContent, interaction?: LivePreviewInteraction) {
    this.emitted = content;
    this.change(content, interaction);
  }

  private async load(event: Event) {
    const input = event.target as HTMLInputElement;
    const file = input.files?.[0];
    input.value = "";
    if (!file) return;
    if (file.size > MAX_GIF_BYTES) {
      this.error = `Choose a GIF of at most ${MAX_GIF_BYTES / 1024 / 1024} MB.`;
      return;
    }
    try {
      const source = decodeGif(new Uint8Array(await file.arrayBuffer()));
      if (source.frames.length > MAX_GIF_FRAMES) {
        this.error = `Choose a GIF with at most ${MAX_GIF_FRAMES} frames.`;
        return;
      }
      this.source = source;
      this.crop = DEFAULT_CROP;
      this.error = "";
      this.emit(cropFrames(source, this.catalogue, this.crop));
    } catch (error) {
      this.error = gifError(error);
    }
  }

  private recrop(field: keyof GifCrop, { value, interaction }: SliderControlChange) {
    if (!this.source) return;
    this.crop = { ...this.crop, [field]: value };
    this.emit(cropFrames(this.source, this.catalogue, this.crop), interaction);
  }

  private draw() {
    const canvas = this.renderRoot.querySelector("canvas");
    const frame = this.content.frames[this.shown] ?? this.content.frames[0];
    const context = canvas?.getContext("2d");
    if (!canvas || !context) return;
    const { width, height } = this.catalogue;
    const image = context.createImageData(width, height);
    for (let index = 0; index < width * height; index++) {
      const hex = frame?.pixels.slice(index * 6, index * 6 + 6) ?? "";
      image.data.set(hex.length === 6 ? [0, 2, 4].map(start => parseInt(hex.slice(start, start + 2), 16)) : [0, 0, 0], index * 4);
      image.data[index * 4 + 3] = 255;
    }
    context.putImageData(image, 0, 0);
  }

  private slider(field: keyof GifCrop, label: string, minimum: number) {
    return html`<govee-slider-control .label=${label} .value=${this.crop[field]} .minimum=${minimum} .maximum=${100}
      .disabled=${this.disabled || !this.source}
      @value-changed=${({ detail }: CustomEvent<SliderControlChange>) => this.recrop(field, detail)}></govee-slider-control>`;
  }

  protected override render() {
    const { width, height } = this.catalogue;
    const frames = this.content.frames;
    const seconds = frames.reduce((total, frame) => total + frame.duration, 0) / 1000;
    return html`
      <section class="parameter-group">
        <label class="field"><span>GIF file</span>
          <input type="file" accept="image/gif" ?disabled=${this.disabled} @change=${this.load}>
        </label>
        ${this.error ? html`<p role="alert">${this.error}</p>` : nothing}
        ${frames.length ? html`<p>${frames.length} ${frames.length === 1 ? "frame" : "frames"}, ${seconds.toFixed(1)} s.
          ${this.source ? nothing : "Choose the GIF again to change its crop."}</p>` : html`<p>Choose a GIF to show on the light.</p>`}
        ${this.slider("zoom", "Zoom", 10)}
        ${this.slider("x", "Horizontal position", 0)}
        ${this.slider("y", "Vertical position", 0)}
      </section>
      ${frames.length ? html`<section class="card">
        <canvas width=${width} height=${height} aria-label="GIF preview" style="aspect-ratio: ${width} / ${height}"></canvas>
      </section>` : nothing}`;
  }

  static override styles = [advancedEffectEditorStyles, css`
    :host { display: grid; gap: var(--studio-section-gap); }
    canvas { display: block; width: min(100%, 260px); margin: 0 auto; image-rendering: pixelated; background: #000; }
    [role="alert"] { color: var(--studio-danger); }
  `];
}

if (!customElements.get("govee-gif-editor")) customElements.define("govee-gif-editor", GifEditor);
