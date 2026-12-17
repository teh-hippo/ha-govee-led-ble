import { LitElement, css, html, nothing } from "lit";
import { property, state } from "lit/decorators.js";

import type { CheckboxControlChange } from "./checkbox-control";
import "./checkbox-control";
import type { LivePreviewInteraction } from "./live-preview-controller";
import type { SliderControlChange } from "./slider-control";
import "./slider-control";
import {
  studioBaseStyles,
  studioCardStyles,
  studioFormStyles,
} from "./studio-styles";
import {
  cloneVideoProfileContent,
  updateVideoSetting,
  videoSettingIncluded,
} from "./profile-model";
import type {
  RelativeBrightness,
  VideoProfileContent,
  VideoRelativeBrightnessEdge,
  VideoScalarField,
  VideoScalarSetting,
  VideoSettingDescriptor,
  VideoZonesSetting,
} from "./types";
import { clampInteger } from "./ui-utils";

const BRIGHTNESS_EDGE_OPTIONS = [
  { key: "left", label: "Left" },
  { key: "top", label: "Top" },
  { key: "right", label: "Right" },
  { key: "bottom", label: "Bottom" },
] as const satisfies ReadonlyArray<{
  key: VideoRelativeBrightnessEdge;
  label: string;
}>;

function uniformRelativeBrightnessValue(
  relativeBrightness: RelativeBrightness,
): number | undefined {
  const values = Object.values(relativeBrightness);
  return values.every((value) => value === values[0]) ? values[0] : undefined;
}

function uniformBrightnessControlValue(
  relativeBrightness: RelativeBrightness,
  minimum: number,
  maximum: number,
): number {
  const uniform = uniformRelativeBrightnessValue(relativeBrightness);
  if (uniform !== undefined) {
    return uniform;
  }
  return clampInteger(
    Object.values(relativeBrightness).reduce((sum, value) => sum + value, 0) /
      Object.values(relativeBrightness).length,
    minimum,
    maximum,
  );
}

function applyUniformRelativeBrightness(
  value: number,
  setting: VideoZonesSetting,
): RelativeBrightness {
  const next = clampInteger(value, setting.min, setting.max);
  return Object.fromEntries(setting.zones.map(zone => [zone, next]));
}

export class GoveeVideoProfileEditor extends LitElement {
  @property({ attribute: false })
  public content?: VideoProfileContent;

  @property({ attribute: false })
  public settings: readonly VideoSettingDescriptor[] = [];

  @property({ type: Boolean })
  public disabled = false;

  private interaction: LivePreviewInteraction = "committed";

  @state()
  private pendingSettings = new Set<string>();

  protected override render() {
    if (!this.content) {
      return html`
        <section class="card empty-state" role="status">
          <h3 class="section-title">Video profile unavailable</h3>
          <p class="muted">Load a video profile to edit video-sync settings.</p>
        </section>
      `;
    }
    const scalarSettings = this.settings.filter(
      (setting): setting is VideoScalarSetting => setting.kind === "scalar",
    );
    const zoneSettings = this.settings.filter(
      (setting): setting is VideoZonesSetting => setting.kind === "zones",
    );
    const generalFields = scalarSettings.flatMap(setting =>
      this.settingIncluded(setting)
        ? setting.fields.filter(field => field.section === "general")
        : [],
    );
    const imageFields = scalarSettings.flatMap(setting =>
      this.settingIncluded(setting)
        ? setting.fields.filter(field => field.section === "image")
        : [],
    );

    return html`
      <div class="editor-grid">
        <section class="card">
          <h3 class="section-title">Included settings</h3>
          <p class="muted">Unchecked settings are left unchanged on the device.</p>
          ${this.settings.map(setting => this.renderCheckboxField(
            `Include ${setting.label.toLowerCase()}`,
            this.settingIncluded(setting),
            checked => this.toggleSetting(setting, checked),
          ))}
        </section>
        <section class="card" ?hidden=${!generalFields.length &&
          !scalarSettings.some(setting => this.settingIncluded(setting) && setting.blank_screen_policy !== null)}>
          <div class="parameter-stack">
            ${generalFields.map(field => this.renderScalarField(field))}
            ${scalarSettings.filter(setting => this.settingIncluded(setting) && setting.blank_screen_policy !== null)
              .map(setting => this.renderBlankScreenPolicy(setting))}
          </div>
        </section>
        <section class="card" ?hidden=${!imageFields.length}>
          <h3 class="section-title">Image</h3>
          <div class="parameter-stack">
            ${imageFields.map(field => this.renderScalarField(field))}
          </div>
        </section>
        ${zoneSettings.map(setting => this.renderZoneSetting(setting))}
      </div>
    `;
  }

  private settingIncluded(setting: VideoSettingDescriptor): boolean {
    return this.pendingSettings.has(setting.id) || (this.content ? videoSettingIncluded(this.content, setting) : false);
  }

  private toggleSetting(setting: VideoSettingDescriptor, included: boolean): void {
    const pending = new Set(this.pendingSettings);
    if (included && setting.kind === "scalar" && setting.fields.some(field => field.control.default === null)) {
      pending.add(setting.id);
    } else {
      pending.delete(setting.id);
    }
    this.pendingSettings = pending;
    this.updateContent(content => updateVideoSetting(content, setting, included));
  }

  private renderScalarField(field: VideoScalarField) {
    if (field.when_true && !Boolean(this.content?.[field.when_true])) return nothing;
    const value = this.content?.[field.key] ?? field.control.default;
    if (field.control.kind === "switch") {
      return this.renderCheckboxField(field.label, Boolean(value), checked =>
        this.updateContent(content => { content[field.key] = checked; }));
    }
    if (field.control.kind === "select") {
      const control = field.control;
      return html`
        <label class="field">
          <span>${field.label}</span>
          <select
            aria-label=${field.label}
            ?disabled=${this.disabled}
            @change=${(event: Event) => {
              const selected = (event.target as HTMLSelectElement).value;
              const option = control.options.find(candidate => String(candidate.value) === selected);
              if (option) this.updateContent(content => { content[field.key] = option.value; });
            }}
          >
            ${control.options.map(option => html`
              <option value=${String(option.value)} .selected=${value === option.value}>${option.label}</option>
            `)}
          </select>
        </label>
      `;
    }
    const control = field.control;
    if (control.default === null) {
      return html`
        <label class="field">
          <span>${field.label}</span>
          <input type="number" min=${control.min} max=${control.max} step="1"
            aria-label=${field.label} placeholder="Choose a position" ?disabled=${this.disabled}
            .value=${typeof value === "number" ? String(value) : ""}
            @change=${(event: Event) => {
              const input = event.target as HTMLInputElement;
              if (input.value === "") this.updateContent(content => { content[field.key] = null; });
              else if (input.reportValidity()) this.updateScalarNumber(field, input.valueAsNumber, "committed");
            }} />
          <span class="muted">Blank leaves the device unchanged.</span>
        </label>
      `;
    }
    if (!control.endpoints) {
      return this.renderRangeField(
        field.label,
        typeof value === "number" ? value : control.default,
        control.min,
        control.max,
        next => this.updateContent(content => {
          content[field.key] = clampInteger(next, control.min, control.max);
        }),
      );
    }
    return this.renderEndpointRangeField(field, typeof value === "number" ? value : control.default);
  }

  private renderEndpointRangeField(field: VideoScalarField, value: number) {
    const control = field.control.kind === "number" ? field.control : undefined;
    if (!control?.endpoints) return nothing;
    return html`
      <label class="range-field white-balance-field">
        <span class="parameter-label">${field.label}</span>
        <div class="slider-with-endpoints">
          <input
            type="range"
            min=${control.min}
            max=${control.max}
            .value=${String(clampInteger(value, control.min, control.max))}
            aria-label=${field.label}
            ?disabled=${this.disabled}
            @input=${(event: Event) => this.updateScalarNumber(field, Number((event.target as HTMLInputElement).value), "changing")}
            @change=${(event: Event) => this.updateScalarNumber(field, Number((event.target as HTMLInputElement).value), "committed")}
          />
          <div class="endpoint-labels" aria-hidden="true">
            <span>${control.endpoints[0]}</span>
            <span>${control.endpoints[1]}</span>
          </div>
        </div>
      </label>
    `;
  }

  private updateScalarNumber(field: VideoScalarField, value: number, interaction: LivePreviewInteraction): void {
    const control = field.control;
    if (control.kind !== "number") return;
    this.updateContent(content => {
      content[field.key] = clampInteger(value, control.min, control.max);
    }, interaction);
  }

  private renderBlankScreenPolicy(setting: VideoScalarSetting) {
    const policy = setting.blank_screen_policy;
    if (!policy) return nothing;
    return html`
      ${this.renderCheckboxField(
        "Edit blank-screen policy",
        this.content?.blank_screen_detection !== undefined,
        checked => this.updateContent(content => {
          if (checked) {
            content.blank_screen_detection = policy.default_detection;
            content.blank_screen_low_brightness_duration_seconds = policy.default_low_brightness_seconds;
            content.blank_screen_same_tone_duration_seconds = policy.default_same_tone_seconds;
          } else {
            delete content.blank_screen_detection;
            delete content.blank_screen_low_brightness_duration_seconds;
            delete content.blank_screen_same_tone_duration_seconds;
          }
        }),
      )}
      <p class="muted">Without policy editing, the device's blank-screen policy is retained.</p>
      ${this.content?.blank_screen_detection === undefined ? nothing : html`
        <label class="field"><span>Blank-screen detection</span>
          <select aria-label="Blank-screen detection" ?disabled=${this.disabled}
            @change=${(event: Event) => this.updateContent(content => {
              content.blank_screen_detection = Number((event.target as HTMLSelectElement).value);
            })}>
            <option value="1" .selected=${this.content.blank_screen_detection === 1}>Low brightness</option>
            <option value="2" .selected=${this.content.blank_screen_detection === 2}>Same tone</option>
          </select>
        </label>
        ${(["blank_screen_low_brightness_duration_seconds", "blank_screen_same_tone_duration_seconds"] as const)
          .map((field, index) => {
            const choices = index === 0 ? policy.timer_choices?.low_brightness : policy.timer_choices?.same_tone;
            const current = this.content?.[field];
            return html`
            <label class="field"><span>${index === 0 ? "Low-brightness seconds" : "Same-tone seconds"}</span>
              ${choices ? html`<select ?disabled=${this.disabled}
                @change=${(event: Event) => this.updateContent(content => {
                  content[field] = Number((event.target as HTMLSelectElement).value);
                })}>
                ${current !== undefined && !choices.includes(current)
                  ? html`<option selected disabled>${current} s</option>` : nothing}
                ${choices.map(seconds => html`<option value=${seconds} .selected=${seconds === current}>
                  ${seconds % 60 === 0 ? `${seconds / 60} min` : `${seconds} s`}</option>`)}
              </select>` : html`<input type="number"
                min=${policy.duration_min}
                max=${policy.duration_max}
                step="1" ?disabled=${this.disabled}
                .value=${String(this.content?.[field] ?? 0)}
                @change=${(event: Event) => {
                  const input = event.target as HTMLInputElement;
                  if (input.value !== "" && input.reportValidity()) this.updateContent(content => {
                    content[field] = input.valueAsNumber;
                  });
                }} />`}
            </label>`;
          })}
      `}
    `;
  }

  private renderZoneSetting(setting: VideoZonesSetting) {
    if (!this.settingIncluded(setting)) return nothing;
    const brightness = this.zoneBrightness(setting);
    const mixedBrightness = uniformRelativeBrightnessValue(brightness) === undefined;
    const uniformBrightness = uniformBrightnessControlValue(brightness, setting.min, setting.max);
    const labelForEdge = (edge: VideoRelativeBrightnessEdge) =>
      BRIGHTNESS_EDGE_OPTIONS.find(option => option.key === edge)?.label ?? edge;
    return html`
      <section class="card brightness-card">
        <div class="card-heading">
          <h3 class="section-title">${setting.label}</h3>
          ${mixedBrightness ? html`<span class="status-chip">Mixed edges</span>` : nothing}
        </div>
        <div class="parameter-stack">
          ${setting.partial ? html`
            <p class="section-note muted">Unedited zones stay unchanged on the device.  Sliders show defaults until edited.</p>
          ` : nothing}
          ${this.renderRangeField(
            "Uniform brightness",
            uniformBrightness,
            setting.min,
            setting.max,
            value => this.updateContent(content => { content[setting.key] = applyUniformRelativeBrightness(value, setting); }),
            mixedBrightness ? "relative-brightness-note" : undefined,
          )}
          ${mixedBrightness ? html`
            <p class="section-note muted" id="relative-brightness-note">
              Zones differ. Adjust Uniform brightness to align all zones, or adjust them individually.
            </p>
          ` : nothing}
          <div class="screen-brightness" role="group" aria-label="Screen edge brightness">
            ${setting.zones.includes("top") ? this.renderScreenEdgeControl(setting, "top", labelForEdge("top"), brightness.top) : nothing}
            ${setting.zones.includes("left") ? this.renderScreenEdgeControl(setting, "left", labelForEdge("left"), brightness.left) : nothing}
            <div class="virtual-screen" aria-hidden="true">
              ${setting.zones.map(edge => html`
                <span
                  class="screen-edge screen-edge-${edge}"
                  style=${`--edge-level: ${brightness[edge] / setting.max}`}
                ></span>
              `)}
              <div class="screen-image"><span>Screen</span></div>
              <div class="screen-stand"></div>
            </div>
            ${setting.zones.includes("right") ? this.renderScreenEdgeControl(setting, "right", labelForEdge("right"), brightness.right) : nothing}
            ${setting.zones.includes("bottom") ? this.renderScreenEdgeControl(setting, "bottom", labelForEdge("bottom"), brightness.bottom) : nothing}
          </div>
        </div>
      </section>
    `;
  }

  private zoneBrightness(setting: VideoZonesSetting): RelativeBrightness {
    const value = this.content?.[setting.key];
    const existing = typeof value === "object" && value !== null ? value : {};
    return Object.fromEntries(setting.zones.map(zone => [zone, typeof existing[zone] === "number" ? existing[zone] : setting.default]));
  }

  private renderCheckboxField(
    label: string,
    checked: boolean,
    changed: (checked: boolean) => void,
  ) {
    return html`
      <govee-checkbox-control
        .label=${label}
        .checked=${checked}
        .disabled=${this.disabled}
        @checked-changed=${(event: CustomEvent<CheckboxControlChange>) => changed(event.detail.checked)}
      ></govee-checkbox-control>
    `;
  }

  private renderRangeField(
    label: string,
    value: number,
    minimum: number,
    maximum: number,
    changed: (value: number) => void,
    describedBy?: string,
  ) {
    return html`
      <govee-slider-control
        .label=${label}
        .value=${value}
        .minimum=${minimum}
        .maximum=${maximum}
        .describedBy=${describedBy}
        .disabled=${this.disabled}
        @value-changed=${(event: CustomEvent<SliderControlChange>) =>
          this.runInteraction(event.detail.interaction, () => changed(event.detail.value))}
      ></govee-slider-control>
    `;
  }

  private renderScreenEdgeControl(
    setting: VideoZonesSetting,
    edge: VideoRelativeBrightnessEdge,
    label: string,
    value: number,
  ) {
    return html`
      <label class="screen-edge-control edge-control-${edge}">
        <span class="parameter-label">${label}</span>
        <input
          type="range"
          min=${setting.min}
          max=${setting.max}
          .value=${String(value)}
          aria-label=${label}
          ?disabled=${this.disabled}
          @input=${(event: Event) => this.updateRelativeBrightnessEdge(
            setting, edge, Number((event.target as HTMLInputElement).value), "changing")}
          @change=${(event: Event) => this.updateRelativeBrightnessEdge(
            setting, edge, Number((event.target as HTMLInputElement).value), "committed")}
        />
      </label>
    `;
  }

  private updateRelativeBrightnessEdge(
    setting: VideoZonesSetting,
    edge: VideoRelativeBrightnessEdge,
    value: number,
    interaction: LivePreviewInteraction,
  ): void {
    this.updateContent(content => {
      const current = setting.partial ? { ...(content[setting.key] as RelativeBrightness ?? {}) } : this.zoneBrightness(setting);
      current[edge] = clampInteger(value, setting.min, setting.max);
      content[setting.key] = current;
    }, interaction);
  }

  private updateContent(
    changed: (content: VideoProfileContent) => void,
    interaction: LivePreviewInteraction = this.interaction,
  ): void {
    if (!this.content) return;
    const next = cloneVideoProfileContent(this.content);
    changed(next);
    this.emitContent(next, interaction);
  }

  private emitContent(
    content: VideoProfileContent,
    interaction: LivePreviewInteraction = "committed",
  ): void {
    this.dispatchEvent(
      new CustomEvent<{
        content: VideoProfileContent;
        interaction: LivePreviewInteraction;
      }>("content-changed", {
        detail: { content: cloneVideoProfileContent(content), interaction },
        bubbles: true,
        composed: true,
      }),
    );
  }

  private runInteraction(
    interaction: LivePreviewInteraction,
    changed: () => void,
  ): void {
    this.interaction = interaction;
    try {
      changed();
    } finally {
      this.interaction = "committed";
    }
  }

  static override styles = [
    studioBaseStyles,
    studioCardStyles,
    studioFormStyles,
    css`
      :host {
        --video-edge-control-width: 72px;
        --video-screen-min-width: 260px;
        --video-screen-max-width: 560px;
        --video-screen-row-min-height: 220px;
        --video-screen-padding: var(--studio-spacing-md);
        --video-screen-radius: 14px;
        --video-screen-image-radius: 7px;
        --video-screen-shadow-offset: 18px;
        --video-screen-shadow-blur: 34px;
        --video-stand-offset: 18px;
        --video-stand-width: 28%;
        --video-stand-height: 14px;
        --video-stand-stroke: 4px;
        --video-edge-inset: var(--studio-spacing-2xl);
        --video-edge-thickness: 5px;
        --video-edge-border-inset: 3px;
        --video-horizontal-label-width: 48px;
        --video-horizontal-slider-min-width: 120px;
        --video-range-label-min-width: 118px;
        --video-vertical-slider-min-height: 130px;
        --video-mobile-edge-control-width: 52px;
        --video-mobile-screen-size: 160px;
        --video-mobile-horizontal-label-width: 42px;
        --video-mobile-vertical-slider-min-height: 90px;
        --video-screen-label-letter-spacing: 0.08em;
        --video-edge-near-glow-blur: 8px;
        --video-edge-near-glow-spread: 2px;
        --video-edge-far-glow-blur: 20px;
        --video-edge-far-glow-spread: 5px;
        --video-status-chip-inline-padding: 9px;
        display: block;
        color: var(--primary-text-color);
      }

      p {
        margin-top: 0;
      }

      .editor-grid {
        display: grid;
        grid-template-columns: repeat(2, minmax(0, 1fr));
        gap: var(--studio-section-gap);
      }

      .brightness-card {
        grid-column: 1 / -1;
      }

      .muted,
      .endpoint-labels {
        color: var(--studio-muted);
        font-size: var(--studio-parameter-label-size);
        line-height: var(--studio-muted-line-height);
      }

      .section-note {
        margin: calc(0px - var(--studio-tight-gap)) 0 0;
      }

      .screen-brightness {
        display: grid;
        grid-template:
          ". top ." auto
          "left screen right" minmax(var(--video-screen-row-min-height), 1fr)
          ". bottom ." auto
          / var(--video-edge-control-width)
          minmax(var(--video-screen-min-width), var(--video-screen-max-width))
          var(--video-edge-control-width);
        align-items: center;
        justify-content: center;
        gap: var(--studio-spacing-lg);
        padding: var(--studio-spacing-lg) 0 var(--studio-spacing-4xl);
      }

      .virtual-screen {
        position: relative;
        grid-area: screen;
        width: 100%;
        aspect-ratio: 16 / 10;
        padding: var(--video-screen-padding);
        border: var(--studio-border-width) solid
          color-mix(in srgb, var(--studio-muted) 55%, transparent);
        border-radius: var(--video-screen-radius);
        background: #181b22;
        box-shadow:
          0 var(--video-screen-shadow-offset) var(--video-screen-shadow-blur)
            rgb(15 23 42 / 18%),
          inset 0 0 0 var(--studio-border-width) rgb(255 255 255 / 6%);
      }

      @supports not (color: color-mix(in srgb, black, white)) {
        .virtual-screen {
          border: var(--studio-border-width) solid var(--studio-muted);
        }
      }

      .screen-image {
        display: grid;
        width: 100%;
        height: 100%;
        place-items: center;
        overflow: hidden;
        border-radius: var(--video-screen-image-radius);
        color: rgb(255 255 255 / 62%);
        background:
          radial-gradient(circle at 72% 24%, rgb(64 186 255 / 42%), transparent 31%),
          radial-gradient(circle at 25% 72%, rgb(126 87 255 / 38%), transparent 36%),
          linear-gradient(145deg, #24334b, #101724 62%, #1e1633);
        font-size: var(--studio-parameter-label-size);
        font-weight: var(--studio-font-weight-emphasis);
        letter-spacing: var(--video-screen-label-letter-spacing);
        text-transform: uppercase;
      }

      .screen-stand {
        position: absolute;
        bottom: calc(0px - var(--video-stand-offset));
        left: 50%;
        width: var(--video-stand-width);
        height: var(--video-stand-height);
        border-bottom: var(--video-stand-stroke) solid #353b47;
        transform: translateX(-50%);
      }

      .screen-stand::before {
        position: absolute;
        top: 0;
        left: 50%;
        width: var(--video-stand-stroke);
        height: var(--studio-spacing-lg);
        background: #353b47;
        content: "";
        transform: translateX(-50%);
      }

      .screen-edge {
        position: absolute;
        z-index: var(--studio-z-raised);
        border-radius: var(--studio-pill-radius);
        background: rgb(67 168 255);
        box-shadow:
          0 0 var(--video-edge-near-glow-blur)
            var(--video-edge-near-glow-spread) rgb(67 168 255 / 72%),
          0 0 var(--video-edge-far-glow-blur)
            var(--video-edge-far-glow-spread) rgb(67 168 255 / 34%);
        opacity: calc(0.12 + var(--edge-level) * 0.88);
        pointer-events: none;
      }

      .screen-edge-top,
      .screen-edge-bottom {
        right: var(--video-edge-inset);
        left: var(--video-edge-inset);
        height: var(--video-edge-thickness);
      }

      .screen-edge-top {
        top: var(--video-edge-border-inset);
      }

      .screen-edge-bottom {
        bottom: var(--video-edge-border-inset);
      }

      .screen-edge-left,
      .screen-edge-right {
        top: var(--video-edge-inset);
        bottom: var(--video-edge-inset);
        width: var(--video-edge-thickness);
      }

      .screen-edge-left {
        left: var(--video-edge-border-inset);
      }

      .screen-edge-right {
        right: var(--video-edge-border-inset);
      }

      .screen-edge-control {
        display: grid;
        align-items: center;
        gap: var(--studio-compact-gap);
        min-width: 0;
      }

      .screen-edge-control input {
        min-width: 0;
      }

      .edge-control-top,
      .edge-control-bottom {
        grid-template-columns:
          var(--video-horizontal-label-width)
          minmax(var(--video-horizontal-slider-min-width), 1fr);
      }

      .edge-control-top input,
      .edge-control-bottom input {
        min-height: var(--studio-control-height);
      }

      .edge-control-top {
        grid-area: top;
      }

      .edge-control-bottom {
        grid-area: bottom;
      }

      .edge-control-left,
      .edge-control-right {
        grid-template-rows:
          auto
          minmax(var(--video-vertical-slider-min-height), 1fr);
        justify-items: center;
        height: 100%;
      }

      .edge-control-left {
        grid-area: left;
      }

      .edge-control-right {
        grid-area: right;
      }

      .edge-control-left input,
      .edge-control-right input {
        width: var(--studio-control-height);
        height: 100%;
        writing-mode: vertical-lr;
        direction: rtl;
      }

      .card-heading {
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: var(--studio-spacing-lg);
        margin-bottom: var(--studio-section-title-gap);
      }

      .card-heading h3 {
        margin-bottom: 0;
      }

      .range-field {
        grid-template-columns:
          minmax(var(--video-range-label-min-width), auto)
          minmax(0, 1fr);
        align-items: center;
        gap: var(--studio-control-gap);
        margin-top: 0;
      }

      .range-field input[type="range"] {
        width: 100%;
        min-width: 0;
      }

      .white-balance-field {
        align-items: start;
      }

      .slider-with-endpoints {
        display: grid;
        gap: var(--studio-tight-gap);
        min-width: 0;
      }

      .endpoint-labels {
        display: flex;
        justify-content: space-between;
        font-size: var(--studio-caption-size);
        font-weight: var(--studio-font-weight-semibold);
      }

      .status-chip {
        padding: var(--studio-micro-gap)
          var(--video-status-chip-inline-padding);
        border-radius: var(--studio-pill-radius);
        color: var(--studio-blue);
        background: var(--studio-blue-soft);
        font-size: var(--studio-caption-size);
        font-weight: var(--studio-font-weight-emphasis);
        white-space: nowrap;
      }

      .empty-state h3,
      .empty-state p {
        margin-bottom: 0;
      }

      .empty-state h3 {
        margin-bottom: var(--studio-compact-gap);
      }

      /* Uses one card column when HA's docked sidebar reduces the editor workspace. */
      @media (max-width: 1320px) {
        .editor-grid {
          grid-template-columns: 1fr;
        }

        .brightness-card {
          grid-column: auto;
        }
      }

      /* Compresses the screen-edge visualisation to the minimum usable phone geometry. */
      @media (max-width: 560px) {
        .range-field {
          grid-template-columns: 1fr;
        }

        .screen-brightness {
          grid-template:
            ". top ." auto
            "left screen right" minmax(var(--video-mobile-screen-size), 1fr)
            ". bottom ." auto
            / var(--video-mobile-edge-control-width)
            minmax(var(--video-mobile-screen-size), 1fr)
            var(--video-mobile-edge-control-width);
          gap: var(--studio-compact-gap);
        }

        .edge-control-top,
        .edge-control-bottom {
          grid-template-columns:
            minmax(0, 1fr)
            var(--video-mobile-horizontal-label-width);
        }

        .edge-control-top .parameter-label,
        .edge-control-bottom .parameter-label {
          grid-column: 1 / -1;
        }

        .edge-control-left,
        .edge-control-right {
          grid-template-rows:
            auto
            minmax(var(--video-mobile-vertical-slider-min-height), 1fr)
            auto;
        }
      }
    `,
  ];
}

declare global {
  interface HTMLElementTagNameMap {
    "govee-video-profile-editor": GoveeVideoProfileEditor;
  }
}

if (!customElements.get("govee-video-profile-editor")) {
  customElements.define(
    "govee-video-profile-editor",
    GoveeVideoProfileEditor,
  );
}
