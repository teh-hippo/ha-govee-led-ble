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
