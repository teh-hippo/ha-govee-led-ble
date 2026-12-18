import { css, html, LitElement } from "lit";
import { decodeDrawingCatalogue, renderDrawing } from "../../../src/drawing-editor";
import { studioTokenStyles } from "../../../src/studio-styles";

const catalogue = decodeDrawingCatalogue({
  format: "curtain", width: 20, height: 26, max_layers: 5, duration_max: 30000,
  content: {
    kind: "drawing", mode: "overlay", background: [255, 255, 255], brightness: 100,
    layers: [{
      role: "overlay", target: "all", action: 0, speed: 0, duration: 500, priority: 1,
      pixels: [[255, 0, 0], ...Array(519).fill(null)],
    }],
  },
});

class DrawingFixture extends LitElement {
  static override styles = [studioTokenStyles, css`
    :host { display: block; max-width: 480px; margin: auto; font: 16px system-ui; }
  `];

  private content = catalogue.content;

  protected override render() {
    return html`
      <h2>H70B1 · Curtain Lights</h2>
      <p>Studio drawing preview. No device connected. Refresh to reset.</p>
      ${renderDrawing(this.content, catalogue, false, content => {
        this.content = content;
        this.requestUpdate();
      }, true)}
    `;
  }
}

customElements.define("govee-drawing-fixture", DrawingFixture);
