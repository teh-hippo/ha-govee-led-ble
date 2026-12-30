import { html, nothing, type TemplateResult } from "lit";

import {
  ADVANCED_HELP_CONTENT,
  type AdvancedHelpKey,
} from "./advanced-help";
import {
  fillBounds,
  selectionQuantity,
  withSelectionQuantity,
} from "./advanced-effect-model";
import {
  DISTRIBUTION_COLOUR_FIELDS,
} from "./advanced-effect-editor-model";
import "./info-control";
import type { SliderControlChange } from "./slider-control";
import type { EffectLayer, LayerLimits } from "./types";
import { clampInteger } from "./ui-utils";

export function renderFillPatternControls(
  layer: EffectLayer,
  patterns: LayerLimits["fill_patterns"],
  lights: number | null,
  disabled: boolean,
  update: (update: Partial<EffectLayer["selection"]>) => void,
  choose: (pattern: LayerLimits["fill_patterns"][number]) => void,
): TemplateResult {
  const selection = layer.selection;
  const chosen = patterns.find((pattern) => pattern.type === selection.type);
  return html`
    <div class="fill-pattern-controls parameter-stack">
      <div class="subsection-heading">
        <h4>Fill Pattern</h4>
        ${renderAdvancedHelp("fillPattern")}
      </div>
      <label class="field">
        ${renderFieldLabel("Type", "fillPatternType")}
        <select
          aria-label="Fill pattern type"
          .value=${chosen ? String(selection.type) : ""}
          ?disabled=${disabled}
          @change=${(event: Event) => {
            const type = Number((event.target as HTMLSelectElement).value);
            const pattern = patterns.find((each) => each.type === type);
            if (pattern) choose(pattern);
          }}
        >
          ${chosen
            ? nothing
            : html`<option value="" disabled .selected=${true}>Choose a type</option>`}
          ${patterns.map((pattern) => html`
            <option value=${pattern.type} .selected=${selection.type === pattern.type}>${pattern.label}</option>
          `)}
        </select>
      </label>
      ${chosen?.parameters.map((parameter) => {
        const { key, label } = parameter;
        return renderNumberField(
          label,
          key === "quantity" ? selectionQuantity(selection) : selection[key as "param_1" | "param_2"],
          (value) => update(key === "quantity" ? withSelectionQuantity(value) : { [key]: value }),
          disabled,
          fillBounds(parameter, layer, lights),
        );
      })}
    </div>
  `;
}

export function renderDistribution(
  layer: EffectLayer, methods: LayerLimits["distributions"], disabled: boolean, updateDistribution: (update: Partial<EffectLayer["distribution"]>) => void, updateLayer: (update: Partial<EffectLayer>) => void,
): TemplateResult {
  const method = layer.distribution.method;
  const knownMethod = Object.hasOwn(methods, method);
  const [forward, backward] = methods[method]?.directions ?? [];
  return html`
    <section class="card">
      <div class="section-heading">
        <h3 class="section-title">Distribution</h3>
        ${renderAdvancedHelp("distribution")}
      </div>
      <div class="parameter-stack">
        <label class="field">
          ${renderFieldLabel("Method", "distributionMethod")}
          <select
            .value=${knownMethod ? String(method) : ""}
            ?disabled=${disabled}
            @change=${(event: Event) => updateDistribution({ method: Number((event.target as HTMLSelectElement).value) })}
          >
            ${knownMethod
              ? nothing
              : html`<option value="" disabled .selected=${true}>Choose a method</option>`}
            ${methods.map(({ label }, value) => html`<option value=${value}>${label}</option>`)}
          </select>
        </label>
        ${forward
          ? html`
              <label class="field">
                <span>Direction</span>
                <select
                  .value=${layer.distribution.backwards ? "backwards" : "forwards"}
                  ?disabled=${disabled}
                  @change=${(event: Event) => updateDistribution({
                    backwards: (event.target as HTMLSelectElement).value === "backwards",
                  })}
                >
                  <option value="forwards">${forward}</option>
                  <option value="backwards">${backward}</option>
                </select>
              </label>
            `
          : nothing}
        <div class="parameter-grid">
          ${DISTRIBUTION_COLOUR_FIELDS.map((field) =>
            renderRangeField(
              field.label,
              layer[field.key],
              (value) => updateLayer({ [field.key]: value }),
              disabled,
              field.help,
            ),
          )}
        </div>
      </div>
    </section>
  `;
}

export function renderRangeField(
  label: string,
  value: number,
  changed: (value: number) => void,
  disabled: boolean,
  help?: AdvancedHelpKey,
): TemplateResult {
  return html`
    <govee-slider-control
      .label=${label}
      .value=${value}
      .minimum=${0}
      .maximum=${255}
      .valueText=${String(value)}
      .hideValueText=${true}
      .disabled=${disabled}
      @value-changed=${(event: CustomEvent<SliderControlChange>) =>
        changed(event.detail.value)}
    >
      ${help ? renderAdvancedHelp(help, "help") : nothing}
    </govee-slider-control>
  `;
}

export function renderNumberField(
  label: string,
  value: number,
  changed: (value: number) => void,
  disabled: boolean,
  options: {
    minimum?: number;
    maximum?: number;
    help?: AdvancedHelpKey;
  } = {},
): TemplateResult {
  const {
    minimum = 0,
    maximum = 255,
    help,
  } = options;
  return html`
    <label class="field">
      ${renderFieldLabel(label, help)}
      <input
        type="number"
        min=${minimum}
        max=${maximum}
        .value=${String(value)}
        ?disabled=${disabled}
        @change=${(event: Event) => changed(clampInteger(Number((event.target as HTMLInputElement).value), minimum, maximum))}
      />
    </label>
  `;
}

function renderFieldLabel(
  label: string,
  help?: AdvancedHelpKey,
): TemplateResult {
  return html`
    <span class="field-label-with-help">
      <span>${label}</span>
      ${help ? renderAdvancedHelp(help) : nothing}
    </span>
  `;
}

export function renderAdvancedHelp(
  key: AdvancedHelpKey,
  slot?: string,
): TemplateResult {
  const content = ADVANCED_HELP_CONTENT[key];
  return html`
    <govee-info-control
      slot=${slot ?? nothing}
      .label=${content.label}
      .text=${content.text}
    ></govee-info-control>
  `;
}
