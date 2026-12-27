import { LitElement, css, html, nothing } from "lit";
import { property, state } from "lit/decorators.js";
import { blankCustomEffect, fitPalette, paletteBounds } from "./effect-editor-model";
import type { LivePreviewInteraction } from "./live-preview-controller";
import "./palette-editor";
import type { SliderControlChange } from "./slider-control";
import "./slider-control";
import { studioActionStyles, studioBaseStyles, studioCardStyles, studioFormStyles } from "./studio-styles";
import type { DiyEffectFamily, EffectPair, ModelEffectCatalogue, PaletteCatalogue, PaletteCombinedContent, PaletteContent, RGB } from "./types";
import { clonePalette } from "./ui-utils";

const sequenceCardStyles = css`
  .sequence {
    gap: var(--studio-spacing-lg);
  }

  .sequence-header {
    display: none;
  }

  .effect-row {
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto;
    align-items: start;
    gap: var(--studio-control-gap);
    padding: var(--studio-spacing-lg);
    border: var(--studio-border-width) solid var(--studio-border);
    border-radius: var(--studio-control-radius);
    background: var(--secondary-background-color, #f5f6f8);
  }

  .order-cell {
    align-self: center;
  }

  .effect-field {
    grid-column: 1 / -1;
  }

  .row-menu {
    grid-column: 2;
    grid-row: 1;
  }
`;

const mixedPairs = (content: PaletteCombinedContent): EffectPair[] => content.effects;
const withMixedPairs = (content: PaletteCombinedContent, effects: EffectPair[]): PaletteCombinedContent => ({ ...content, effects });

export class GoveeCustomEffectEditor extends LitElement {
  @property({ attribute: false }) public content?: PaletteContent | PaletteCombinedContent;
  @property({ attribute: false }) public catalogue?: ModelEffectCatalogue;
  @property({ type: Boolean }) public disabled = false;
  @state() private openRowMenuIndex?: number;
  private draggedEffectIndex?: number;
  private pointerDragId?: number;
  private pointerDragIndex?: number;
  private pointerDropIndex?: number;
  private pointerDragHandle?: HTMLElement;
  private pointerDragActive = false;
  private pointerStartX = 0;
  private pointerStartY = 0;

  private readonly windowPointerDown = (event: PointerEvent): void => {
    if (this.openRowMenuIndex === undefined) {
      return;
    }
    const menu = this.shadowRoot?.querySelector<HTMLDetailsElement>(
      `[data-row-menu-index="${this.openRowMenuIndex}"]`,
    );
    if (!menu || event.composedPath().includes(menu)) {
      return;
    }
    this.openRowMenuIndex = undefined;
  };

  public override connectedCallback(): void {
    super.connectedCallback();
    window.addEventListener("pointerdown", this.windowPointerDown);
  }

  public override disconnectedCallback(): void {
    window.removeEventListener("pointerdown", this.windowPointerDown);
    super.disconnectedCallback();
  }

  protected override willUpdate(changed: Map<PropertyKey, unknown>): void {
    if (changed.has("content") && this.openRowMenuIndex !== undefined &&
        (this.content?.kind !== "palette_combined" || this.openRowMenuIndex >= this.content.effects.length)) {
      this.openRowMenuIndex = undefined;
    }
  }

  protected override updated(): void {
    if (!this.content) return;
    if (this.content.kind === "palette") {
      const variation = this.shadowRoot?.querySelector<HTMLSelectElement>("select[data-single-variation]");
      if (variation) variation.value = String(this.content.variant);
      return;
    }
    this.content.effects.forEach((pair, index) => {
      const family = this.effectFamily(pair, true);
      const effect = this.shadowRoot?.querySelector<HTMLSelectElement>(`select[data-effect-index="${index}"]`);
      const variation = this.shadowRoot?.querySelector<HTMLSelectElement>(`select[data-variation-index="${index}"]`);
      if (effect) effect.value = family?.id ?? `unknown:${pair.family}`;
      if (variation) variation.value = String(pair.variant);
    });
  }

  protected override render() {
    return this.content && this.catalogue?.palette ? this.renderPaletteContent() : nothing;
  }
  private renderPaletteContent() {
    if (!this.content || !this.catalogue) return nothing;
    if (this.content.kind === "palette_combined" && this.catalogue.palette?.sections) {
      return this.renderSections(this.content, this.catalogue.palette.sections);
    }
    const rateLabel =
      this.content?.kind === "palette" &&
      this.effectFamily(this.content)?.rate === "sensitivity"
        ? "Sensitivity"
        : "Speed";
    const pairs = this.content?.kind === "palette_combined"
      ? mixedPairs(this.content)
      : this.content?.kind === "palette"
        ? [this.content]
        : [];
    const minimum = Math.max(
      this.content.kind === "palette_combined" ? this.catalogue.palette!.speed_min : 0,
      ...pairs.map((pair) => this.content?.kind === "palette_combined"
        ? this.effectFamily(pair)?.multi_rate_min ?? this.effectFamily(pair)?.rate_min ?? 0
        : this.effectFamily(pair)?.rate_min ?? 0),
    );
    const maximum = Math.min(
      this.content.kind === "palette_combined" ? this.catalogue.palette!.speed_max : 100,
      ...pairs.map((pair) => this.effectFamily(pair)?.rate_max ?? 100),
    );

    return html`
      ${this.content?.kind === "palette_combined"
        ? html`
            <section class="card effect-card">
              <h3 class="section-title">
                Effect Layers
              </h3>
              ${this.renderSequence(this.content)}
            </section>
          `
        : nothing}

      <section class="card parameters-card">
        <div class="parameter-stack">
          ${this.renderSingleVariation()}
          ${this.content.kind === "palette" ? this.renderPaletteSwitch(this.content) : nothing}
          ${this.content.kind === "palette" ? this.renderPaletteSettings(this.content) : nothing}
          <div class="parameter-group">
            <span class="parameter-label">Colours</span>
            ${this.renderPalette()}
            ${this.content.kind === "palette" ? this.renderSecondary(this.content) : nothing}
          </div>
          ${minimum === maximum ? nothing : html`<govee-slider-control
            .label=${rateLabel}
            .value=${this.content.speed}
            .minimum=${minimum}
            .maximum=${maximum}
            .disabled=${this.disabled || minimum > maximum}
            @value-changed=${(event: CustomEvent<SliderControlChange>) =>
              this.emitContent({
                ...this.content!,
                speed: event.detail.value,
              }, event.detail.interaction)}
          ></govee-slider-control>`}
        </div>
      </section>
    `;
  }

  private renderSections(content: PaletteCombinedContent, { names, effects }: NonNullable<PaletteCatalogue["sections"]>) {
    const catalogue = { ...this.catalogue!, palette: { ...this.catalogue!.palette!, effects } };
    const sections = content.effects.map((pair, index) => {
      const label = names[index];
      const change = (next: EffectPair, interaction: LivePreviewInteraction = "committed") => {
        const updated = content.effects.map((current, n) => n === index ? next : current);
        this.emitContent({ ...content, effects: updated }, interaction);
      };
      const section: PaletteContent = {
        kind: "palette", ...pair, speed: pair.speed ?? content.speed, palette: pair.palette ?? content.palette,
      };
      return html`
        <section class="card effect-card">
          <label class="field">
            <span class="field-label">${label}</span>
            <select aria-label=${`${label} effect`} ?disabled=${this.disabled} @change=${(event: Event) => {
              const code = Number((event.target as HTMLSelectElement).value);
              const selected = blankCustomEffect("palette", catalogue, code);
              if (selected.kind === "palette") change(selected);
            }}>
              ${effects.map(effect => html`<option value=${effect.family} .selected=${effect.family === pair.family}>${effect.label}</option>`)}
            </select>
          </label>
          <govee-custom-effect-editor .catalogue=${catalogue} .content=${section} .disabled=${this.disabled}
            @content-changed=${(event: CustomEvent<{content: PaletteContent; interaction: LivePreviewInteraction}>) => {
              event.stopPropagation();
              change(event.detail.content, event.detail.interaction);
            }}></govee-custom-effect-editor>
        </section>
      `;
    });
    const both = content.effects.length === 2;
    if (!both && (content.effects.length !== 1 || catalogue.palette.multi_max < 2)) return sections;
    return html`
      ${sections}
      <button type="button" ?disabled=${this.disabled} @click=${() => {
        if (this.disabled) return;
        const [first] = content.effects;
        if (both) {
          this.emitContent({ ...content, effects: [first] });
          return;
        }
        const draft = blankCustomEffect("palette_combined", catalogue);
        if (draft.kind === "palette_combined" && draft.effects[1]) {
          this.emitContent({ ...content, effects: [first, draft.effects[1]] });
        }
      }}>${both ? "Remove" : "Add"} ${names[1].toLowerCase()}</button>
    `;
  }

  private renderPaletteSwitch(content: PaletteContent) {
    const family = this.effectFamily(content);
    if (!family?.switch_label) return nothing;
    return html`<label class="field parameter-group">
      <input type="checkbox" ?disabled=${this.disabled} .checked=${content.enabled ?? family.switch_default}
        @change=${(event: Event) => this.emitContent({ ...content, enabled: (event.target as HTMLInputElement).checked })}>
      ${family.switch_label}
    </label>`;
  }

  private variantSettings(content: PaletteContent, variant: number) {
    return (this.effectFamily(content)?.settings ?? []).filter(setting => setting.variants?.includes(variant) ?? true);
  }

  private renderPaletteSettings(content: PaletteContent) {
    const values = content as unknown as Record<string, unknown>;
    const update = (name: string, value: number, interaction?: LivePreviewInteraction) =>
      this.emitContent({ ...content, [name]: value } as PaletteContent, interaction);
    return this.variantSettings(content, content.variant).map(setting => {
      const value = typeof values[setting.name] === "number" ? values[setting.name] as number : setting.default;
      if (!setting.options) {
        return html`<govee-slider-control .label=${setting.label} .value=${value} .minimum=${setting.min} .maximum=${setting.max}
          .disabled=${this.disabled}
          @value-changed=${(event: CustomEvent<SliderControlChange>) => update(setting.name, event.detail.value, event.detail.interaction)}
        ></govee-slider-control>`;
      }
      return html`<label class="field parameter-group">
        <span class="parameter-label">${setting.label}</span>
        <select aria-label=${setting.label} ?disabled=${this.disabled}
          @change=${(event: Event) => update(setting.name, Number((event.target as HTMLSelectElement).value))}>
          ${setting.options.map((label, index) => html`
            <option value=${setting.min + index} .selected=${value === setting.min + index}>${label}</option>
          `)}
        </select>
      </label>`;
    });
  }

  private renderSecondary(content: PaletteContent) {
    const bounds = this.effectFamily(content)?.secondary;
    if (!bounds || !content.secondary) return nothing;
    return html`
      <span class="parameter-label">${bounds[1] === 1 ? "Background" : "Secondary colours"}</span>
      <govee-palette-editor .palette=${content.secondary} .minColours=${bounds[0]} .maxColours=${bounds[1]}
        .disabled=${this.disabled}
        @palette-changed=${(event: CustomEvent<{palette: RGB[]; interaction: LivePreviewInteraction}>) =>
          this.emitContent({ ...content, secondary: clonePalette(event.detail.palette) }, event.detail.interaction)}
      ></govee-palette-editor>
    `;
  }

  private renderSingleVariation() {
    if (
      !this.content || this.content.kind !== "palette"
    ) {
      return nothing;
    }
    const content = this.content;
    const family = this.effectFamily(content);
    const variations = family?.variations ?? [];
    const knownVariation = variations.some(
      (variation) => variation.variant === content.variant,
    );
    if (knownVariation && variations.length <= 1) {
      return nothing;
    }
    return html`
      <label class="field parameter-group">
        <span class="parameter-label">${family?.line_width ? "Direction" : "Variation"}</span>
        <select
          aria-label=${family?.line_width ? "Direction" : "Variation"}
          data-single-variation
          ?disabled=${this.disabled}
          @change=${(event: Event) => {
            const variant = Number(
              (event.target as HTMLSelectElement).value,
            );
            const next: Record<string, unknown> = { ...content, variant };
            const kept = new Set(this.variantSettings(content, variant).map(setting => setting.name));
            for (const setting of this.effectFamily(content)?.settings ?? []) {
              if (!kept.has(setting.name)) delete next[setting.name];
            }
            this.emitContent(next as unknown as PaletteContent);
          }}
        >
          ${knownVariation
            ? nothing
            : html`
                <option value=${String(content.variant)} .selected=${true}>
                  Unknown variation ${content.variant}
                </option>
              `}
          ${variations.map(
            (variation) => html`
              <option
                value=${String(variation.variant)}
                .selected=${variation.variant === content.variant}
              >
                ${variation.label}
              </option>
            `,
          )}
        </select>
      </label>
      ${family?.line_width ? html`
        <label class="field parameter-group">
          <span class="parameter-label">Line width</span>
          <select aria-label="Line width" ?disabled=${this.disabled}
            @change=${(event: Event) => this.emitContent({ ...content, line_width: Number((event.target as HTMLSelectElement).value) })}>
            ${["Narrow", "Medium", "Wide"].map((label, i) => html`
              <option value=${i + 1} .selected=${(content.line_width ?? 2) === i + 1}>${label}</option>
            `)}
          </select>
        </label>
      ` : nothing}
    `;
  }

  private renderSequence(content: PaletteCombinedContent) {
    const atCapacity =
      mixedPairs(content).length >= this.catalogue!.palette!.multi_max;
    return html`
      <div class="sequence-table">
        <div class="sequence-header" aria-hidden="true">
          <span>Order</span>
          <span>Effect</span>
          <span>Variation</span>
          <span></span>
        </div>
        <ol class="sequence">
          ${mixedPairs(content).map((pair, index) => this.effectRow(pair, index))}
        </ol>
      </div>
      ${atCapacity
        ? nothing
        : html`
            <button
              class="add-step"
              type="button"
              title="Add layer"
              aria-label="Add layer"
              ?disabled=${this.disabled}
              @click=${this.addEffect}
            >
              +
            </button>
          `}
    `;
  }

  private effectRow(pair: EffectPair, index: number) {
    const family = this.effectFamily(pair, true);
    const variations = family?.variations ?? [];
    return html`
      <li
        class="effect-row"
        data-effect-index=${index}
        @dragover=${this.effectDraggedOver}
        @dragleave=${this.effectDragLeft}
        @drop=${(event: DragEvent) => this.effectDropped(index, event)}
      >
        <div class="order-cell">
          ${this.disabled
            ? nothing
            : html`
                <button
                  class="drag-handle"
                  type="button"
                  draggable="true"
                  title="Drag Layer ${index + 1} to reorder"
                  aria-label="Reorder Layer ${index +
                  1}. Drag or use Arrow Up and Arrow Down."
                  @dragstart=${(event: DragEvent) =>
                    this.effectDragStarted(index, event)}
                  @dragend=${this.effectDragEnded}
                  @pointerdown=${(event: PointerEvent) =>
                    this.effectPointerStarted(index, event)}
                  @pointermove=${this.effectPointerMoved}
                  @pointerup=${this.effectPointerFinished}
                  @pointercancel=${this.effectPointerFinished}
                  @keydown=${(event: KeyboardEvent) =>
                    this.effectDragKeyPressed(index, event)}
                >
                  ⋮⋮
                </button>
              `}
          <span class="layer-heading">Layer ${index + 1}</span>
        </div>
        <label class="field effect-field">
          <span class="field-label">Effect</span>
          <select
            aria-label="Layer ${index + 1} effect"
            data-effect-index=${index}
            ?disabled=${this.disabled}
            @change=${(event: Event) =>
              this.effectFamilyChanged(
                index,
                (event.target as HTMLSelectElement).value,
              )}
          >
            ${family
              ? nothing
              : html`
                  <option
                    value=${`unknown:${pair.family}`}
                    .selected=${true}
                  >
                    Unknown effect ${pair.family}
                  </option>
                `}
            ${this.compatibleFamilies(index).map(
              (effect) => html`
                <option
                  value=${effect.id}
                  .selected=${effect.id === family?.id}
                >
                  ${effect.label}
                </option>
              `,
            )}
          </select>
        </label>
        <label class="field effect-field">
          <span class="field-label">Variation</span>
          <select
            aria-label="Layer ${index + 1} variation"
            data-variation-index=${index}
            ?disabled=${this.disabled}
            @change=${(event: Event) =>
              this.effectVariationChanged(
                index,
                Number((event.target as HTMLSelectElement).value),
              )}
          >
            ${variations.some(
              (variation) => variation.variant === pair.variant,
            )
              ? nothing
              : html`
                  <option value=${String(pair.variant)} .selected=${true}>
                    Unknown variation ${pair.variant}
                  </option>
                `}
            ${variations.map(
              (variation) => html`
                <option
                  value=${String(variation.variant)}
                  .selected=${variation.variant === pair.variant}
                >
                  ${variation.label}
                </option>
              `,
            )}
          </select>
        </label>
        ${this.content?.kind === "palette_combined" &&
        mixedPairs(this.content).length > 1
          ? this.disabled
            ? html`
                <button
                  class="row-menu-trigger"
                  type="button"
                  aria-label="Layer actions for Layer ${index + 1}"
                  disabled
                >
                  ⋮
                </button>
              `
            : html`
                <details
                  class="row-menu"
                  data-row-menu-index=${index}
                  ?open=${this.openRowMenuIndex === index}
                  @toggle=${(event: Event) =>
                    this.rowMenuToggled(index, event)}
                  @keydown=${(event: KeyboardEvent) =>
                    this.rowMenuKeyPressed(index, event)}
                >
                  <summary aria-label="Layer actions for Layer ${index + 1}">
                    ⋮
                  </summary>
                  <div class="row-menu-popover">
                    <button
                      class="danger delete-action"
                      type="button"
                      @click=${() => {
                        this.openRowMenuIndex = undefined;
                        this.removeEffect(index);
                      }}
                    >
                      Remove
                    </button>
                  </div>
                </details>
              `
          : nothing}
      </li>
    `;
  }

  private get multiFamilies(): DiyEffectFamily[] {
    return this.catalogue?.palette?.effects.filter((effect) => effect.supports_multi) ?? [];
  }

  private compatibleFamilies(replacing?: number): DiyEffectFamily[] {
    if (this.content?.kind !== "palette_combined") return [];
    const others = this.content.effects.filter((_pair, index) => index !== replacing);
    const bounds = paletteBounds(this.catalogue!.palette!, others);
    return this.multiFamilies.filter(family =>
      (family.palette_min ?? bounds.min) <= bounds.max && (family.palette_max ?? bounds.max) >= bounds.min);
  }

  private renderPalette() {
    const content = this.content!;
    const bounds = paletteBounds(this.catalogue!.palette!, content.kind === "palette" ? [content] : content.effects);
    return html`
      <govee-palette-editor
        .palette=${this.content!.palette}
        .minColours=${bounds.min}
        .maxColours=${bounds.max}
        .disabled=${this.disabled}
        @palette-changed=${(
          event: CustomEvent<{
            palette: RGB[];
            interaction: LivePreviewInteraction;
          }>,
        ) => {
          this.emitContent({
            ...this.content!,
            palette: clonePalette(event.detail.palette),
          }, event.detail.interaction);
        }}
      ></govee-palette-editor>
    `;
  }

  private effectFamilyChanged(index: number, familyId: string): void {
    const family = this.multiFamilies.find((effect) => effect.id === familyId);
    const variation = family?.variations[0];
    if (!family || !variation) {
      return;
    }
    this.replaceEffect(index, {
      family: family.family,
      variant: variation.variant,
    });
  }

  private effectVariationChanged(index: number, variant: number): void {
    if (this.content?.kind !== "palette_combined") {
      return;
    }
    const current = mixedPairs(this.content)[index];
    if (!current) {
      return;
    }
    this.replaceEffect(index, { ...current, variant });
  }

  private replaceEffect(index: number, pair: EffectPair): void {
    if (this.content?.kind !== "palette_combined") {
      return;
    }
    const effects = mixedPairs(this.content).map((effect, effectIndex) =>
      effectIndex === index ? pair : effect,
    );
    this.emitContent(withMixedPairs(this.content, effects));
  }

  private addEffect(): void {
    if (
      this.disabled ||
      this.content?.kind !== "palette_combined" ||
      mixedPairs(this.content).length >= this.catalogue!.palette!.multi_max
    ) {
      return;
    }
    const compatible = this.compatibleFamilies();
    const next = compatible[mixedPairs(this.content).length] ?? compatible[0];
    const variation = next?.variations[0];
    if (!next || !variation) {
      return;
    }
    const effects = [
      ...mixedPairs(this.content),
      { family: next.family, variant: variation.variant },
    ];
    this.emitContent(withMixedPairs(this.content, effects));
  }

  private removeEffect(index: number): void {
    if (this.content?.kind !== "palette_combined") {
      return;
    }
    const effects = mixedPairs(this.content).filter(
      (_effect, effectIndex) => effectIndex !== index,
    );
    this.emitContent(withMixedPairs(this.content, effects));
    const focusIndex = Math.min(index, effects.length - 1);
    void this.updateComplete.then(() => {
      requestAnimationFrame(() => {
        this.shadowRoot
          ?.querySelector<HTMLElement>(
            `[data-effect-index="${focusIndex}"] select`,
          )
          ?.focus();
      });
    });
  }

  private reorderEffect(from: number, to: number): void {
    if (
      this.disabled ||
      this.content?.kind !== "palette_combined" ||
      from === to
    ) {
      return;
    }
    const effects = [...mixedPairs(this.content)];
    const [moving] = effects.splice(from, 1);
    effects.splice(to, 0, moving);
    this.emitContent(withMixedPairs(this.content, effects));
  }

  private effectDragStarted(index: number, event: DragEvent): void {
    if (this.disabled) {
      event.preventDefault();
      return;
    }
    this.draggedEffectIndex = index;
    const row = (event.currentTarget as HTMLElement).closest<HTMLElement>(
      ".effect-row",
    );
    if (event.dataTransfer) {
      event.dataTransfer.effectAllowed = "move";
      event.dataTransfer.setData("text/plain", String(index));
      if (row && typeof event.dataTransfer.setDragImage === "function") {
        const bounds = row.getBoundingClientRect();
        event.dataTransfer.setDragImage(
          row,
          Math.max(0, event.clientX - bounds.left),
          Math.max(0, event.clientY - bounds.top),
        );
      }
    }
    row?.classList.add("dragging");
  }

  private readonly effectDraggedOver = (event: DragEvent): void => {
    if (this.disabled || this.draggedEffectIndex === undefined) {
      return;
    }
    event.preventDefault();
    this.shadowRoot
      ?.querySelectorAll(".effect-row.drop-target")
      .forEach((row) => row.classList.remove("drop-target"));
    (event.currentTarget as HTMLElement).classList.add("drop-target");
  };

  private readonly effectDragLeft = (event: DragEvent): void => {
    const row = event.currentTarget as HTMLElement;
    if (
      event.relatedTarget instanceof Node &&
      row.contains(event.relatedTarget)
    ) {
      return;
    }
    row.classList.remove("drop-target");
  };

  private effectDropped(index: number, event: DragEvent): void {
    event.preventDefault();
    if (this.draggedEffectIndex === undefined) {
      return;
    }
    this.reorderEffect(this.draggedEffectIndex, index);
    this.draggedEffectIndex = undefined;
    this.clearEffectDragClasses();
  }

  private readonly effectDragEnded = (): void => {
    this.draggedEffectIndex = undefined;
    this.clearEffectDragClasses();
  };

  private effectPointerStarted(index: number, event: PointerEvent): void {
    if (this.disabled || event.pointerType === "mouse") {
      return;
    }
    this.pointerDragId = event.pointerId;
    this.pointerDragIndex = index;
    this.pointerDropIndex = index;
    this.pointerDragHandle = event.currentTarget as HTMLElement;
    this.pointerDragActive = false;
    this.pointerStartX = event.clientX;
    this.pointerStartY = event.clientY;
  }

  private readonly effectPointerMoved = (event: PointerEvent): void => {
    if (
      event.pointerId !== this.pointerDragId ||
      this.pointerDragIndex === undefined
    ) {
      return;
    }
    const handle = this.pointerDragHandle;
    if (!handle) {
      return;
    }
    const row = handle?.closest<HTMLElement>(".effect-row");
    if (!this.pointerDragActive) {
      const distance = Math.hypot(
        event.clientX - this.pointerStartX,
        event.clientY - this.pointerStartY,
      );
      if (distance < 8) {
        return;
      }
      this.pointerDragActive = true;
      row?.classList.add("dragging");
    }
    event.preventDefault();
    const target = this.shadowRoot
      ?.elementFromPoint(event.clientX, event.clientY)
      ?.closest<HTMLElement>(".effect-row");
    const targetIndex = Number(target?.dataset.effectIndex);
    if (!Number.isInteger(targetIndex)) {
      return;
    }
    this.pointerDropIndex = targetIndex;
    this.shadowRoot
      ?.querySelectorAll(".effect-row.drop-target")
      .forEach((candidate) => candidate.classList.remove("drop-target"));
    target?.classList.add("drop-target");
  };

  private readonly effectPointerFinished = (event: PointerEvent): void => {
    if (event.pointerId !== this.pointerDragId) {
      return;
    }
    const from = this.pointerDragIndex;
    const to = this.pointerDropIndex;
    this.pointerDragId = undefined;
    this.pointerDragIndex = undefined;
    this.pointerDropIndex = undefined;
    this.pointerDragHandle = undefined;
    this.pointerDragActive = false;
    this.clearEffectDragClasses();
    if (event.type === "pointercancel") {
      return;
    }
    if (from !== undefined && to !== undefined) {
      this.reorderEffect(from, to);
    }
  };

  private effectDragKeyPressed(
    index: number,
    event: KeyboardEvent,
  ): void {
    if (event.key !== "ArrowUp" && event.key !== "ArrowDown") {
      return;
    }
    event.preventDefault();
    const target = index + (event.key === "ArrowUp" ? -1 : 1);
    if (
      !this.content ||
      this.content?.kind !== "palette_combined" ||
      target < 0 ||
      target >= mixedPairs(this.content).length
    ) {
      return;
    }
    this.reorderEffect(index, target);
    void this.updateComplete.then(() => {
      this.shadowRoot
        ?.querySelectorAll<HTMLButtonElement>(".drag-handle")
        [target]?.focus();
    });
  }

  private clearEffectDragClasses(): void {
    this.shadowRoot
      ?.querySelectorAll(".effect-row.dragging, .effect-row.drop-target")
      .forEach((row) => row.classList.remove("dragging", "drop-target"));
  }

  private rowMenuToggled(index: number, event: Event): void {
    const details = event.currentTarget as HTMLDetailsElement;
    if (details.open) {
      this.openRowMenuIndex = index;
    } else if (this.openRowMenuIndex === index) {
      this.openRowMenuIndex = undefined;
    }
  }

  private rowMenuKeyPressed(index: number, event: KeyboardEvent): void {
    if (event.key !== "Escape") {
      return;
    }
    event.preventDefault();
    this.openRowMenuIndex = undefined;
    void this.updateComplete.then(() => {
      this.shadowRoot
        ?.querySelectorAll<HTMLElement>(".row-menu summary")
        [index]?.focus();
    });
  }

  private effectFamily(
    pair: EffectPair,
    multiOnly = false,
  ): DiyEffectFamily | undefined {
    return (multiOnly ? this.multiFamilies : this.catalogue?.palette?.effects)?.find(
      (effect) => effect.family === pair.family,
    );
  }

  private emitContent(
    content: PaletteContent | PaletteCombinedContent,
    interaction: LivePreviewInteraction = "committed",
  ): void {
    const catalogue = this.catalogue!.palette!;
    const bounds = content.kind === "palette_combined" && catalogue.sections
      ? { min: catalogue.palette_min, max: catalogue.palette_max }
      : paletteBounds(catalogue, content.kind === "palette" ? [content] : content.effects);
    if (bounds.min > bounds.max) return;
    content = { ...content, palette: fitPalette(content.palette, bounds, catalogue.default_palette) };
    this.dispatchEvent(
      new CustomEvent<{
        content: PaletteContent | PaletteCombinedContent;
        interaction: LivePreviewInteraction;
      }>("content-changed", {
        detail: { content, interaction },
        bubbles: true,
        composed: true,
      }),
    );
  }


  static override styles = [
    studioBaseStyles,
    studioCardStyles,
    studioActionStyles,
    studioFormStyles,
    css`
    :host {
      --effect-layer-drag-handle-width: 32px;
      --effect-layer-drag-icon-size: 18px;
      --effect-layer-drag-letter-spacing: -5px;
      --effect-layer-order-min-width: 72px;
      --effect-layer-menu-icon-size: 22px;
      --effect-layer-menu-width: 120px;
      display: block;
    }

    p {
      margin-top: 0;
    }

    .parameters-card {
      margin-top: var(--studio-section-gap);
    }

    .sequence-table {
      --effect-layer-columns:
        minmax(var(--effect-layer-order-min-width), 0.45fr)
        minmax(0, 1fr)
        minmax(0, 1fr)
        var(--studio-control-height);
      container-type: inline-size;
    }

    .sequence-header,
    .effect-row {
      display: grid;
      grid-template-columns: var(--effect-layer-columns);
      align-items: center;
      gap: var(--studio-spacing-lg);
    }

    .sequence-header {
      margin-bottom: var(--studio-spacing-sm);
      color: var(--studio-muted);
      font-size: var(--studio-caption-size);
      font-weight: var(--studio-font-weight-bold);
    }

    .sequence {
      display: grid;
      gap: var(--studio-compact-gap);
      margin: 0 0 var(--studio-spacing-sm);
      padding: 0;
      list-style: none;
    }

    .effect-row {
      position: relative;
      transition:
        background-color var(--studio-transition-duration) ease,
        box-shadow var(--studio-transition-duration) ease,
        opacity var(--studio-transition-duration) ease;
    }

    .effect-row.dragging {
      opacity: 0.5;
    }

    .effect-row.drop-target {
      border-radius: var(--studio-control-radius);
      background: var(--studio-blue-soft);
      box-shadow: inset 0 calc(0px - var(--studio-strong-border-width))
        var(--studio-blue);
    }

    .order-cell {
      display: flex;
      align-items: center;
      gap: var(--studio-compact-gap);
      min-width: 0;
    }

    .drag-handle {
      display: grid;
      width: var(--effect-layer-drag-handle-width);
      height: var(--studio-control-height);
      flex: 0 0 var(--effect-layer-drag-handle-width);
      place-items: center;
      padding: 0;
      border: 0;
      border-radius: var(--studio-control-radius);
      color: var(--studio-muted);
      background: transparent;
      cursor: grab;
      font-size: var(--effect-layer-drag-icon-size);
      letter-spacing: var(--effect-layer-drag-letter-spacing);
      touch-action: none;
      user-select: none;
    }

    .drag-handle:active {
      cursor: grabbing;
    }

    .drag-handle:focus-visible {
      outline: var(--studio-focus-width) solid var(--studio-blue);
      outline-offset: var(--studio-focus-offset);
    }

    .layer-heading {
      overflow: hidden;
      color: var(--primary-text-color);
      font-size: var(--studio-subheading-size);
      font-weight: var(--studio-font-weight-emphasis);
      text-overflow: ellipsis;
      white-space: nowrap;
    }

    .effect-field {
      margin-top: 0;
      min-width: 0;
    }

    .field-label {
      display: none;
      font-size: var(--studio-caption-size);
      font-weight: var(--studio-font-weight-emphasis);
    }

    .effect-field select {
      width: 100%;
      min-height: var(--studio-control-height);
      padding: var(--studio-field-padding);
      border: var(--studio-border-width) solid var(--studio-border);
      border-radius: var(--studio-control-radius);
      color: var(--primary-text-color);
      background: var(--secondary-background-color, #f5f6f8);
    }

    .row-menu {
      position: relative;
      width: var(--studio-control-height);
      justify-self: end;
    }

    .row-menu summary,
    .row-menu-trigger {
      display: grid;
      width: var(--studio-control-height);
      height: var(--studio-control-height);
      place-items: center;
      border: var(--studio-border-width) solid var(--studio-border);
      border-radius: var(--studio-round-radius);
      color: var(--studio-muted);
      background: var(--studio-card);
      cursor: pointer;
      list-style: none;
    }

    .row-menu-trigger {
      cursor: not-allowed;
      font-size: var(--effect-layer-menu-icon-size);
    }

    .row-menu summary::-webkit-details-marker {
      display: none;
    }

    .row-menu-popover {
      position: absolute;
      z-index: var(--studio-z-popover);
      top: calc(var(--studio-control-height) + var(--studio-tight-gap));
      right: 0;
      display: grid;
      width: var(--effect-layer-menu-width);
      padding: var(--studio-tight-gap);
      border: var(--studio-border-width) solid var(--studio-border);
      border-radius: var(--studio-popover-radius);
      background: var(--studio-card);
      box-shadow: var(--studio-popover-shadow);
    }

    .row-menu-popover button {
      padding: var(--studio-field-padding);
      border: 0;
      border-radius: var(--studio-swatch-radius);
      color: var(--primary-text-color);
      background: transparent;
      text-align: start;
      cursor: pointer;
    }

    .row-menu-popover .danger.delete-action {
      border: var(--studio-border-width) solid var(--studio-danger);
      color: var(--text-primary-color, #fff);
      background: var(--studio-danger);
    }

    .row-menu-popover .danger.delete-action:hover,
    .row-menu-popover .danger.delete-action:focus-visible {
      background: color-mix(in srgb, var(--studio-danger) 84%, #000);
    }

    .add-step {
      display: grid;
      width: var(--studio-control-height);
      height: var(--studio-control-height);
      place-items: center;
      padding: 0;
      border: var(--studio-border-width) dashed var(--studio-border);
      border-radius: var(--studio-control-radius);
      color: var(--studio-blue);
      background: transparent;
      cursor: pointer;
      font-size: var(--studio-editor-heading-size);
    }

    /* Converts the effect-layer table into labelled cards when its own column is narrow. */
    @container (max-width: 520px) {
      ${sequenceCardStyles}
    }

    @supports not (container-type: inline-size) {
      ${sequenceCardStyles}
    }

    @supports not (color: color-mix(in srgb, black, white)) {
      .row-menu-popover .danger.delete-action:hover,
      .row-menu-popover .danger.delete-action:focus-visible {
        background: var(--studio-danger);
      }
    }

  `];
}

declare global {
  interface HTMLElementTagNameMap {
    "govee-custom-effect-editor": GoveeCustomEffectEditor;
  }
}

if (!customElements.get("govee-custom-effect-editor")) {
  customElements.define(
    "govee-custom-effect-editor",
    GoveeCustomEffectEditor,
  );
}
