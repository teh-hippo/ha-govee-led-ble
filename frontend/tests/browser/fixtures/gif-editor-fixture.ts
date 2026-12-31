import { css, html, LitElement } from "lit";
import { renderGif } from "../../../src/gif-editor";
import type { GifContent } from "../../../src/gif-model";
import { studioBaseStyles, studioCardStyles, studioTokenStyles } from "../../../src/studio-styles";

class GifFixture extends LitElement {
  static override styles = [studioTokenStyles, studioBaseStyles, studioCardStyles, css`
    :host { display: block; max-width: 1100px; margin: auto; padding: var(--studio-editor-padding); }
  `];

  private content: GifContent = { kind: "gif", frames: [] };

  protected override render() {
    return html`<section class="card">${renderGif(this.content, { width: 20, height: 26, budget: 4907, frame_head: 4, bits: [5, 6, 5] }, false, content => {
      this.content = content;
      this.requestUpdate();
    })}</section>`;
  }
}

customElements.define("govee-gif-fixture", GifFixture);
