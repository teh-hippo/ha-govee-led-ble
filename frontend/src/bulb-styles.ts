import { css } from "lit";

export const bulbStyles = css`
  .globe {
    box-sizing: border-box;
    position: relative;
    display: grid;
    place-items: center;
    aspect-ratio: 1;
    border-radius: 46% 46% 50% 50%;
    background: #202632;
    box-shadow: inset 0 0 0 1px var(--studio-border);
  }
  .globe::before {
    content: "";
    position: absolute;
    bottom: 97%;
    width: 32%;
    height: 16%;
    border-radius: 20% 20% 0 0;
    background: var(--studio-muted);
  }
  .globe::after {
    content: "";
    position: absolute;
    inset: 0;
    border-radius: inherit;
    pointer-events: none;
    background: radial-gradient(circle at 40% 35%, transparent 52%, rgb(0 0 0 / 28%) 87%);
  }
  .globe > svg, .globe > canvas { width: 86%; }
`;

export const bulbStringStyles = css`
  .card { container-type: inline-size; }
  .string { touch-action: none; display: grid; grid-template-columns: repeat(auto-fit, minmax(max(10%, var(--studio-touch-target-size)), 1fr)); margin: var(--studio-section-gap) 0; }
  .string:last-child { margin-bottom: 0; }
  @container (width < 440px) {
    .string { grid-template-columns: repeat(auto-fit, minmax(max(20%, var(--studio-touch-target-size)), 1fr)); }
  }
  .bulb {
    position: relative; display: grid; justify-items: center; gap: var(--studio-micro-gap);
    padding: var(--studio-spacing-2xl) 0 var(--studio-spacing-sm); border: none; cursor: crosshair;
    background: transparent; color: var(--primary-text-color); font-size: var(--studio-parameter-label-size);
  }
  .bulb::before, .bulb::after { content: ""; position: absolute; top: var(--studio-spacing-xxs); background: var(--studio-muted); }
  .bulb::before { width: 100%; height: var(--studio-strong-border-width); }
  .bulb::after { width: var(--studio-micro-gap); height: var(--studio-spacing-lg); }
  .bulb .globe { width: min(82%, 86px); pointer-events: none; }
  .globe.off { background: var(--studio-blue-soft); }
`;
