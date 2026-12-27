import { css, html, LitElement, nothing, type PropertyValues } from "lit";
import { property, state } from "lit/decorators.js";
import { advancedEffectEditorStyles } from "./advanced-effect-editor-styles";
import {
  decodeGif, DEFAULT_CROP, gifContent, gifError, MAX_GIF_BYTES,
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
  private request = 0;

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

  private async emit(source: DecodedGif, interaction?: LivePreviewInteraction) {
    const request = ++this.request;
    const content = await gifContent(source, this.catalogue, this.crop);
    if (request !== this.request) return;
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
      this.crop = DEFAULT_CROP;
      await this.emit(source);
      this.source = source;
      this.error = "";
    } catch (error) {
      this.error = gifError(error);
    }
  }

  private recrop(field: keyof GifCrop, { value, interaction }: SliderControlChange) {
    if (!this.source) return;
    this.crop = { ...this.crop, [field]: value };
    this.emit(this.source, interaction).catch((error: unknown) => { this.error = gifError(error); });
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
        <img src="data:image/png;base64,${(frames[this.shown] ?? frames[0]).image}" alt="GIF preview" style="aspect-ratio: ${width} / ${height}">
      </section>` : nothing}`;
  }

  static override styles = [advancedEffectEditorStyles, css`
    :host { display: grid; gap: var(--studio-section-gap); }
    img { display: block; width: min(100%, 260px); margin: 0 auto; image-rendering: pixelated; background: #000; }
    [role="alert"] { color: var(--studio-danger); }
  `];
}

if (!customElements.get("govee-gif-editor")) customElements.define("govee-gif-editor", GifEditor);
