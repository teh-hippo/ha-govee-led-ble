import { expect, test, type Locator, type Page } from "./test";

test.beforeEach(async ({ page }) => {
  await page.goto("/tests/browser/fixtures/palette-editor.html");
});

for (const width of [320, 1440]) {
  test(`Advanced headings fit and layer focus follows keyboard movement at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    const editor = page.locator("govee-advanced-effect-editor");
    const headings = editor.getByRole("heading", { level: 3 });
    await expect(headings).toHaveText([
      "Layers", "Priority", "Colours", "Applied Area", "Brightness", "Distribution",
      "Move Effect within Applied Area", "Move Entire Layer",
    ]);
    expect(await headings.evaluateAll(items => items.every(item => {
      const bounds = item.getBoundingClientRect();
      return bounds.left >= 0 && bounds.right <= window.innerWidth;
    }))).toBe(true);

    await editor.getByRole("button", { name: "Copy current layer" }).tap();
    const copy = editor.getByRole("tab", { name: "Layer 2" });
    await expect(copy).toHaveAttribute("aria-selected", "true");
    await copy.press("ArrowLeft");
    await expect(copy).toBeFocused();
    await expect(editor.getByRole("tablist", { name: "Effect layers" }).getByRole("tab").first()).toHaveAccessibleName("Layer 2");
  });
}

test("the combined palette editor stops removal at the strictest selected family's minimum", async ({ page }) => {
  const context = page.getByTestId("multi-context");
  await context.locator("govee-custom-effect-editor").evaluate(element => {
    const editor = element as HTMLElementTagNameMap["govee-custom-effect-editor"];
    const catalogue = structuredClone(editor.catalogue!);
    catalogue.palette!.effects.find(effect => effect.family === 4)!.palette_min = 3;
    editor.catalogue = catalogue;
  });
  const swatch = context.getByRole("button", { name: /Edit colour 1,/ });
  await touchItem(swatch);
  await expect(context.getByRole("dialog", { name: "Edit colour" })).toBeVisible();
  await expect(context.getByRole("button", { name: "Remove colour 1" })).toHaveCount(0);
});

test("paired palettes can drop and restore only the base", async ({ page }) => {
  const context = page.getByTestId("multi-context");
  const editor = context.locator("govee-custom-effect-editor").first();
  await editor.evaluate(element => {
    const target = element as HTMLElementTagNameMap["govee-custom-effect-editor"];
    const catalogue = target.catalogue!;
    catalogue.palette!.sections = { names: ["Pole", "Base"], effects: catalogue.palette!.effects };
    catalogue.palette!.multi_max = 2;
    const content = target.content!;
    if (content.kind !== "palette_combined") throw new Error("Expected combined palette");
    target.content = { ...content, effects: content.effects.slice(0, 2) };
    target.disabled = true;
  });
  const remove = context.getByRole("button", { name: "Remove base" });
  const add = context.getByRole("button", { name: "Add base" });
  await expect(remove).toBeDisabled();
  await editor.evaluate(element => {
    (element as HTMLElementTagNameMap["govee-custom-effect-editor"]).disabled = false;
  });
  await remove.tap();
  await expect(context.getByTestId("multi-order")).toHaveText("[2]");
  await add.tap();
  await expect(context.getByTestId("multi-order")).toHaveText("[2,1]");
  await expect(add).toHaveCount(0);
});

test("a setting shows only on the variations that have it and is dropped when leaving them", async ({ page }) => {
  const context = page.getByTestId("custom-context");
  const editor = context.locator("govee-custom-effect-editor");
  await editor.evaluate(element => {
    const target = element as HTMLElementTagNameMap["govee-custom-effect-editor"];
    const flow = target.catalogue!.palette!.effects.find(effect => effect.family === 1)!;
    flow.variations = [{ id: "plain", label: "Plain", variant: 1 }, { id: "cover", label: "Cover", variant: 2 }];
    flow.settings = [{ name: "direction", label: "Direction", min: 1, max: 2, default: 2, options: ["Up", "Down"], variants: [2] }];
    target.content = { ...target.content!, variant: 1 } as typeof target.content;
  });
  const direction = context.getByRole("combobox", { name: "Direction" });
  const variation = context.getByRole("combobox", { name: "Variation" });
  await expect(direction).toHaveCount(0);

  await variation.selectOption("2");
  await direction.selectOption("1");
  const content = () => editor.evaluate(element => (element as HTMLElementTagNameMap["govee-custom-effect-editor"]).content);
  await expect.poll(content).toMatchObject({ variant: 2, direction: 1 });

  await variation.selectOption("1");
  await expect(direction).toHaveCount(0);
  expect(await content()).not.toHaveProperty("direction");
});

test("effect sequences retain their card layout without container-query support", async ({ page }) => {
  await page.route("**/src/custom-effect-editor.ts*", async route => {
    const response = await route.fetch();
    await route.fulfill({
      response,
      body: (await response.text()).replaceAll("container-type:", "unsupported-container-type:"),
    });
  });
  await page.reload();
  const context = page.getByTestId("multi-context");
  await expect(context.locator(".sequence-header")).toBeHidden();
  await context.getByRole("combobox", { name: "Layer 1 effect", exact: true }).selectOption({ label: "Breathe" });
  await expect(context.getByTestId("multi-order")).toHaveText("[4,3,4]");
  expect(await context.locator(".effect-row").evaluateAll(rows =>
    rows.every(row => row.scrollWidth <= row.clientWidth),
  )).toBe(true);
});

test("direct-context activates an existing colour from touch completion", async ({
  page,
}) => {
  const context = page.getByTestId("direct-context");
  const swatch = context.getByRole("button", {
    name: /Edit colour 1,/,
  });

  await touchItem(swatch);

  await expect(
    context.getByRole("dialog", { name: "Edit colour" }),
  ).toBeVisible();
  await expect(
    context.getByRole("button", { name: "Remove colour 1" }),
  ).toBeVisible();
});

test("touch compatibility clicks do not double-activate colours", async ({
  page,
}) => {
  const context = page.getByTestId("direct-context");
  const swatch = context.getByRole("button", {
    name: /Edit colour 1,/,
  });

  await touchItem(swatch, { compatibilityClick: true });

  await expect(
    context.getByRole("dialog", { name: "Edit colour" }),
  ).toBeVisible();
  await expect(context.getByRole("listitem")).toHaveCount(3);
  await expect(
    context.getByRole("button", { name: "Remove colour 1" }),
  ).toBeVisible();
});

test("destination-less blur before a touch compatibility click keeps the picker usable", async ({
  page,
}) => {
  const context = page.getByTestId("direct-context");
  await touchItem(context.getByRole("button", { name: /Edit colour 1,/ }));
  const picker = context.getByRole("dialog", { name: "Edit colour" });
  const preset = picker.getByRole("button").first();
  await expect(preset).toBeFocused();

  await preset.blur();

  await expect(picker).toBeVisible();
  await context.getByRole("button", { name: "Remove colour 1" }).dispatchEvent("click", {
    detail: 1,
  });
  await expect(picker).toBeVisible();
  await expect(context.getByRole("listitem")).toHaveCount(3);
  await picker.getByRole("button", { name: "Use #ff453a" }).tap();
  await expect(context.getByRole("button", {
    name: "Edit colour 1, #ff453a. Drag to reorder or use arrow keys.",
  })).toBeVisible();
  await expect(picker).toHaveCount(0);
});

test("secondary touches do not replace the active palette gesture", async ({
  page,
}) => {
  const context = page.getByTestId("direct-context");
  const swatch = context.getByRole("button", {
    name: /Edit colour 1,/,
  });

  await swatch.evaluate((element) => {
    const rect = element.getBoundingClientRect();
    const event = {
      bubbles: true,
      composed: true,
      clientX: rect.left + rect.width / 2,
      clientY: rect.top + rect.height / 2,
      pointerType: "touch",
    };
    element.dispatchEvent(
      new PointerEvent("pointerdown", {
        ...event,
        buttons: 1,
        isPrimary: true,
        pointerId: 7,
      }),
    );
    element.dispatchEvent(
      new PointerEvent("pointerdown", {
        ...event,
        buttons: 1,
        isPrimary: false,
        pointerId: 8,
      }),
    );
    element.dispatchEvent(
      new PointerEvent("pointerup", {
        ...event,
        buttons: 0,
        isPrimary: true,
        pointerId: 7,
      }),
    );
  });
  await settle(page);

  await expect(
    context.getByRole("dialog", { name: "Edit colour" }),
  ).toBeVisible();
});

test("existing and added colours can be changed, reopened, and removed", async ({
  page,
}) => {
  const context = page.getByTestId("direct-context");
  let first = context.getByRole("button", {
    name: /Edit colour 1,/,
  });

  await touchItem(first, { compatibilityClick: true });
  await context.getByRole("button", { name: "Use #ff453a" }).tap();
  first = context.getByRole("button", {
    name: "Edit colour 1, #ff453a. Drag to reorder or use arrow keys.",
  });
  await expect(first).toBeVisible();

  await touchItem(first, { compatibilityClick: true });
  await touchItem(
    context.getByRole("button", { name: "Remove colour 1" }),
    { compatibilityClick: true },
  );
  await expect(context.getByRole("listitem")).toHaveCount(2);

  await context.getByRole("button", { name: "Add colour" }).tap();
  await expect(
    context.getByRole("dialog", { name: "Edit colour" }),
  ).toBeVisible();
  await page.getByTestId("outside").tap();
  await expect(
    context.getByRole("dialog", { name: "Edit colour" }),
  ).toHaveCount(0);

  const added = context.getByRole("button", {
    name: /Edit colour 3,/,
  });
  await touchItem(added, { compatibilityClick: true });
  await context.getByRole("button", { name: "Use #ff9f0a" }).tap();
  await expect(
    context.getByRole("button", {
      name: "Edit colour 3, #ff9f0a. Drag to reorder or use arrow keys.",
    }),
  ).toBeVisible();
});

test("touch cancellation and vertical movement do not activate colours", async ({
  page,
}) => {
  const context = page.getByTestId("direct-context");
  const swatch = context.getByRole("button", {
    name: /Edit colour 1,/,
  });

  await touchItem(swatch, { cancelled: true });
  await expect(
    context.getByRole("dialog", { name: "Edit colour" }),
  ).toHaveCount(0);

  await touchItem(swatch, {
    compatibilityClick: true,
    move: { x: 0, y: 24 },
  });
  await expect(
    context.getByRole("dialog", { name: "Edit colour" }),
  ).toHaveCount(0);
});

test("keyboard activation and outside focus work after a touch without click", async ({
  page,
}) => {
  const context = page.getByTestId("direct-context");
  const swatch = context.getByRole("button", {
    name: /Edit colour 1,/,
  });

  await touchItem(swatch);
  await page.keyboard.press("Escape");
  await expect(
    context.getByRole("dialog", { name: "Edit colour" }),
  ).toHaveCount(0);

  await swatch.focus();
  await swatch.press("Enter");
  await expect(
    context.getByRole("dialog", { name: "Edit colour" }),
  ).toBeVisible();
  await page.getByTestId("outside").focus();
  await expect(
    context.getByRole("dialog", { name: "Edit colour" }),
  ).toHaveCount(0);
});

test("native WebKit drag-and-drop reorders without activating a colour", async ({
  page,
}) => {
  const context = page.getByTestId("direct-context");
  const first = context.getByRole("button", {
    name: "Edit colour 1, #ff0000. Drag to reorder or use arrow keys.",
  });
  const second = context.getByRole("button", {
    name: "Edit colour 2, #00ff00. Drag to reorder or use arrow keys.",
  });

  await first.dragTo(second);

  await expect(
    context.getByRole("button", {
      name: "Edit colour 1, #00ff00. Drag to reorder or use arrow keys.",
    }),
  ).toBeVisible();
  await expect(
    context.getByRole("dialog", { name: "Edit colour" }),
  ).toHaveCount(0);
});

interface TouchItemOptions {
  cancelled?: boolean;
  compatibilityClick?: boolean;
  move?: {
    x: number;
    y: number;
  };
}

async function touchItem(
  item: Locator,
  options: TouchItemOptions = {},
): Promise<void> {
  await item.evaluate(
    (
      element,
      {
        cancelled = false,
        compatibilityClick = false,
        move = { x: 0, y: 0 },
      },
    ) => {
      const rect = element.getBoundingClientRect();
      const start = {
        bubbles: true,
        composed: true,
        isPrimary: true,
        pointerId: 7,
        pointerType: "touch",
        clientX: rect.left + rect.width / 2,
        clientY: rect.top + rect.height / 2,
      };
      element.dispatchEvent(
        new PointerEvent("pointerdown", {
          ...start,
          buttons: 1,
        }),
      );
      if (move.x !== 0 || move.y !== 0) {
        element.dispatchEvent(
          new PointerEvent("pointermove", {
            ...start,
            buttons: 1,
            clientX: start.clientX + move.x,
            clientY: start.clientY + move.y,
          }),
        );
      }
      element.dispatchEvent(
        new PointerEvent(cancelled ? "pointercancel" : "pointerup", {
          ...start,
          buttons: 0,
          clientX: start.clientX + move.x,
          clientY: start.clientY + move.y,
        }),
      );
      if (compatibilityClick && !cancelled) {
        element.dispatchEvent(
          new MouseEvent("click", {
            bubbles: true,
            composed: true,
            detail: 1,
          }),
        );
      }
    },
    options,
  );
  await settle(pageFor(item));
}

function pageFor(locator: Locator): Page {
  return locator.page();
}

async function settle(page: Page): Promise<void> {
  await page.evaluate(
    () =>
      new Promise<void>((resolve) => {
        requestAnimationFrame(() => requestAnimationFrame(() => resolve()));
      }),
  );
}
