import { LitElement, css, html } from "lit";
import { property, state } from "lit/decorators.js";

import {
  studioBaseStyles,
  studioCardStyles,
} from "./studio-styles";
import type { LivePreviewInteraction } from "./live-preview-controller";
import { bulbStringStyles, bulbStyles } from "./bulb-styles";
import type { StaticSegmentDraft } from "./effect-editor-model";
import { rgbToHex } from "./ui-utils";
import type { BulbColours, RGB } from "./types";

export function fillActions(disabled: boolean, fill: () => void, clear: () => void) {
  return html`
    <button class="paint-off" type="button" ?disabled=${disabled} @click=${fill}>Fill all</button>
    <button class="paint-off" type="button" ?disabled=${disabled} @click=${clear}>Clear all</button>`;
}

function isBulbColours(value: RGB | BulbColours): value is BulbColours {
  return Array.isArray(value[0]);
}

export function bulbGlobe(value: StaticSegmentDraft) {
  const lit = value?.flat().some(channel => channel > 0);
  const colours = value ? (isBulbColours(value) ? value : [value, value]).map(rgbToHex) : [];
  return html`<span aria-hidden="true" class="globe ${lit ? "" : "off"}"
    style=${lit ? `background: linear-gradient(${colours.join(", ")})` : ""}></span>`;
}

function bulbLabel(value: StaticSegmentDraft, zones: string[]): string {
  if (!value?.flat().some(channel => channel > 0)) return "off";
  if (!isBulbColours(value)) return rgbToHex(value);
  return value.map((colour, index) => `${zones[index].toLowerCase()} ${rgbToHex(colour)}`).join(", ");
}

export abstract class PaintedStrip extends LitElement {
  @property({ type: Boolean }) public disabled = false;
  private pointer?: number;
  private last?: number;

  protected abstract selectSegment(index: number, interaction: LivePreviewInteraction): void;

  private hit(event: MouseEvent) {
    return (event.target as Element).closest<HTMLElement>("[data-segment]");
  }

  protected pointerStarted(event: PointerEvent) {
    const target = this.hit(event);
    if (!target || this.disabled || !event.isPrimary || this.pointer !== undefined ||
        (event.button !== 0 && event.pointerType !== "touch")) return;
    event.preventDefault();
    this.pointer = event.pointerId;
    this.last = Number(target.dataset.segment);
    target.setPointerCapture(event.pointerId);
    this.selectSegment(this.last, "changing");
  }

  protected pointerMoved(event: PointerEvent) {
    if (event.pointerId !== this.pointer || this.disabled) return;
    const target = this.shadowRoot?.elementFromPoint(event.clientX, event.clientY)?.closest<HTMLElement>("[data-segment]");
    const index = Number(target?.dataset.segment);
    if (Number.isInteger(index) && index !== this.last) {
      this.last = index;
      this.selectSegment(index, "changing");
    }
  }

  protected pointerCompleted(event: PointerEvent) {
    if (event.pointerId !== this.pointer) return;
    const target = this.hit(event);
    if (target?.hasPointerCapture(event.pointerId)) target.releasePointerCapture(event.pointerId);
    this.pointer = undefined;
    if (this.last !== undefined && !this.disabled) this.selectSegment(this.last, "committed");
    this.last = undefined;
  }

  protected segmentClicked(event: MouseEvent) {
    const target = this.hit(event);
    if (target && !this.disabled && event.detail === 0) this.selectSegment(Number(target.dataset.segment), "committed");
  }
}

export class GoveePaintedSegmentEditor extends PaintedStrip {
  @property({ attribute: false })
  public segments: StaticSegmentDraft[] = [];

  @property({ attribute: false })
  public background: RGB = [0, 0, 0];

  @property({ type: Boolean })
  public physical = false;

  @property({ attribute: false })
  public zones?: string[];  // the parts of each bulb, where bulbs are painted part by part

  @state()
  private columns = 0;

  private readonly layoutChanged = (): void => {
    const grid = this.shadowRoot?.querySelector<HTMLElement>(".segments");
    if (grid?.clientWidth) {
      this.columns = getComputedStyle(grid).gridTemplateColumns.split(/\s+/).length;
    }
  };

  public override connectedCallback(): void {
    super.connectedCallback();
    window.addEventListener("resize", this.layoutChanged);
    void this.updateComplete.then(this.layoutChanged);
  }

  public override disconnectedCallback(): void {
    window.removeEventListener("resize", this.layoutChanged);
    super.disconnectedCallback();
  }

  protected override render() {
    const zones = this.zones;
    if (zones) return html`
      <section class="card" aria-labelledby="painted-bulbs-heading">
        <h3 class="section-title" id="painted-bulbs-heading">Bulbs</h3>
        <div class="string" @pointerdown=${this.pointerStarted} @pointermove=${this.pointerMoved}
          @pointerup=${this.pointerCompleted} @pointercancel=${this.pointerCompleted} @click=${this.segmentClicked}>
          ${this.segments.map((value, index) => html`<button class="bulb" type="button" data-segment=${index}
            aria-label="Bulb ${index + 1}, ${bulbLabel(value, zones)}" ?disabled=${this.disabled}>${bulbGlobe(value)}${index + 1}</button>`)}
        </div>
      </section>`;
    return html`
      <section class="card" aria-labelledby="painted-segments-heading">
        <h3 class="section-title" id="painted-segments-heading">
          ${this.physical ? "Physical ICs" : "Painted segments"}
        </h3>
        <div class="segments" @pointerdown=${this.pointerStarted} @pointermove=${this.pointerMoved}
          @pointerup=${this.pointerCompleted} @pointercancel=${this.pointerCompleted} @click=${this.segmentClicked}>
          ${this.segments.map(
            (colour, index) => {
              const off = colour === null;
              const rendered = rgbToHex(off ? this.background : isBulbColours(colour) ? colour[0] : colour);
              return html`
              <button
                type="button"
                data-segment=${index}
                class=${off ? "off" : ""}
                style="--segment-colour: ${rendered}"
                aria-label=${off
                  ? `${this.physical ? "IC" : "Segment"} ${index + 1}, ${this.physical ? "background" : "off"}`
                  : `${this.physical ? "IC" : "Segment"} ${index + 1}, ${rendered}`}
                ?disabled=${this.disabled}
              ><span class="segment-number" aria-hidden="true">${index + 1}</span></button>
              ${this.columns > 0 && (index + 1) % this.columns === 0 && index + 1 < this.segments.length
                ? html`<span class="flow-wrap" aria-hidden="true">${index + 1} &#8629; ${index + 2}</span>`
                : null}
            `;
            },
          )}
        </div>
      </section>
    `;
  }

  protected selectSegment(
    index: number,
    interaction: LivePreviewInteraction,
  ): void {
    this.dispatchEvent(
      new CustomEvent<{
        index: number;
        interaction: LivePreviewInteraction;
      }>("segment-selected", {
        detail: { index, interaction },
        bubbles: true,
        composed: true,
      }),
    );
  }

  static override styles = [studioBaseStyles, studioCardStyles, bulbStyles, bulbStringStyles, css`
    :host {
      display: block;
    }

    .segments {
      display: grid;
      grid-template-columns: repeat(15, minmax(0, 1fr));
      gap: var(--studio-micro-gap);
      touch-action: none;
    }

    .segments button {
      position: relative;
      min-width: 0;
      min-height: var(--studio-paint-segment-height);
      padding: 0;
      border: var(--studio-border-width) solid
        color-mix(in srgb, var(--segment-colour) 70%, #000);
      border-radius: var(--studio-swatch-radius);
      background: var(--segment-colour);
      cursor: crosshair;
    }

    .segment-number {
      position: absolute;
      right: var(--studio-micro-gap);
      bottom: var(--studio-micro-gap);
      padding: 0 var(--studio-micro-gap);
      border-radius: var(--studio-micro-gap);
      background: rgb(0 0 0 / 65%);
      color: #fff;
      font-size: var(--studio-caption-size);
      font-weight: var(--studio-font-weight-semibold);
      line-height: var(--studio-label-line-height);
      pointer-events: none;
    }

    .flow-wrap {
      grid-column: 1 / -1;
      display: flex;
      align-items: center;
      justify-content: center;
      gap: var(--studio-compact-gap);
      color: var(--studio-muted);
      font-size: var(--studio-caption-size);
      line-height: var(--studio-label-line-height);
      pointer-events: none;
    }

    .flow-wrap::before,
    .flow-wrap::after {
      content: "";
      flex: 1;
      border-top: var(--studio-border-width) solid var(--studio-border);
    }

    button:focus-visible {
      outline: var(--studio-focus-width) solid var(--studio-blue);
      outline-offset: var(--studio-focus-offset);
    }

    .segments button.off {
      border-color: color-mix(in srgb, #000 70%, var(--studio-border));
      box-shadow: inset 0 0 0 var(--studio-border-width)
        rgb(255 255 255 / 12%);
    }

    @supports not (color: color-mix(in srgb, black, white)) {
      .segments button {
        border: var(--studio-border-width) solid var(--segment-colour);
      }

      .segments button.off {
        border-color: #000;
      }
    }

    /* Three rows of five segments preserve paint targets on phones. */
    @media (max-width: 600px) {
      .segments {
        grid-template-columns: repeat(5, minmax(0, 1fr));
      }
    }
  `];
}

declare global {
  interface HTMLElementTagNameMap {
    "govee-painted-segment-editor": GoveePaintedSegmentEditor;
  }
}

if (!customElements.get("govee-painted-segment-editor")) {
  customElements.define(
    "govee-painted-segment-editor",
    GoveePaintedSegmentEditor,
  );
}
