export interface RectLike {
  bottom: number;
  height: number;
  left: number;
  right: number;
  top: number;
  width: number;
}

export interface ViewportBounds {
  height: number;
  left: number;
  top: number;
  width: number;
}

export interface PopoverPosition {
  left: number;
  top: number;
}

export interface AnchoredPopoverLayout extends PopoverPosition {
  maxHeight: number;
  placement: "above" | "below";
}

export const INFO_GLYPH = "\u2139\uFE0E";

export function rectIntersectsViewport(
  rect: RectLike,
  viewport: ViewportBounds,
): boolean {
  return (
    rect.bottom > viewport.top &&
    rect.top < viewport.top + viewport.height &&
    rect.right > viewport.left &&
    rect.left < viewport.left + viewport.width
  );
}

function centredLeft(
  trigger: RectLike,
  popover: Pick<RectLike, "width">,
  viewport: ViewportBounds,
  gutter: number,
): number {
  const maximumLeft = Math.max(
    viewport.left + gutter,
    viewport.left + viewport.width - popover.width - gutter,
  );
  return Math.min(
    maximumLeft,
    Math.max(
      viewport.left + gutter,
      trigger.left + (trigger.width - popover.width) / 2,
    ),
  );
}

export function popoverPosition(
  trigger: RectLike,
  popover: Pick<RectLike, "height" | "width">,
  viewport: ViewportBounds,
  gap: number,
  gutter: number,
): PopoverPosition {
  const viewportBottom = viewport.top + viewport.height;
  const left = centredLeft(trigger, popover, viewport, gutter);
  const below = trigger.bottom + gap;
  const above = trigger.top - gap - popover.height;
  const top =
    below + popover.height <= viewportBottom - gutter ||
    below - viewport.top <= trigger.top - viewport.top
      ? below
      : above;

  return {
    left: Math.round(left),
    top: Math.round(
      Math.min(
        Math.max(viewport.top + gutter, top),
        Math.max(
          viewport.top + gutter,
          viewportBottom - popover.height - gutter,
        ),
      ),
    ),
  };
}

export function anchoredPopoverLayout(
  trigger: RectLike,
  popover: Pick<RectLike, "height" | "width">,
  viewport: ViewportBounds,
  gap: number,
  gutter: number,
): AnchoredPopoverLayout {
  const viewportBottom = viewport.top + viewport.height;
  const left = centredLeft(trigger, popover, viewport, gutter);
  const spaceBelow = Math.max(
    0,
    viewportBottom - gutter - trigger.bottom - gap,
  );
  const spaceAbove = Math.max(
    0,
    trigger.top - gap - viewport.top - gutter,
  );
  const placement =
    popover.height <= spaceBelow || spaceBelow >= spaceAbove
      ? "below"
      : "above";
  const maxHeight = placement === "below" ? spaceBelow : spaceAbove;
  const height = Math.min(popover.height, maxHeight);

  return {
    left: Math.round(left),
    top: Math.round(
      placement === "below"
        ? trigger.bottom + gap
        : trigger.top - gap - height,
    ),
    maxHeight: Math.floor(maxHeight),
    placement,
  };
}
