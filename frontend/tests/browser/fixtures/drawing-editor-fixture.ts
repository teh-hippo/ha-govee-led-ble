import { css, html, LitElement } from "lit";
import { decodeDrawingCatalogue, renderDrawing } from "../../../src/drawing-editor";
import { blankDrawing } from "../../../src/drawing-model";
import { picture, words } from "../../drawing-catalogues";
import { studioBaseStyles, studioCardStyles, studioTokenStyles } from "../../../src/studio-styles";

const offered = new URLSearchParams(location.search);
const catalogue = decodeDrawingCatalogue({ ...picture({
  kind: "drawing", mode: "overlay", background: [255, 255, 255], brightness: 100,
  layers: [{
    role: "overlay", target: "all", action: 0, speed: 0, duration: 500, priority: 1,
    pixels: [[255, 0, 0], ...Array(519).fill(null)],
  }],
}), text: offered.has("text") ? words : null, pictures: offered.has("pictures"),
  ...offered.has("unusual") ? { moving_speed: 30, brightness_min: 5 } : {},
  apply_to_all: offered.has("apply-all") });

class DrawingFixture extends LitElement {
  static override styles = [studioTokenStyles, studioBaseStyles, studioCardStyles, css`
    :host {
      display: block;
      max-width: 1100px;
      margin: auto;
      padding: var(--studio-editor-padding);
      color: var(--primary-text-color);
      font-family: var(--paper-font-body1_-_font-family, sans-serif);
    }
  `];

  private content = blankDrawing(catalogue);

  protected override render() {
    return html`
      <section class="card">${renderDrawing(this.content, catalogue, false, content => {
        this.content = content;
        this.requestUpdate();
      })}</section>
    `;
  }
}

customElements.define("govee-drawing-fixture", DrawingFixture);
