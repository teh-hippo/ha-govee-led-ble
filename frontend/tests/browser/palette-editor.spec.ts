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

test("the brightness menu offers two types and keeps any other value until one is picked", async ({ page }) => {
  const editor = page.locator("govee-advanced-effect-editor");
  type Editor = HTMLElementTagNameMap["govee-advanced-effect-editor"];
  await editor.evaluate(element => {
    const target = element as Editor;
    const [layer] = target.content!.layers;
    target.content = { ...target.content!, layers: [[false, 0], [true, 0], [false, 1], [true, 1]].map(([gradient, low]) =>
      ({ ...layer!, brightness_gradient: Boolean(gradient), unknown_type_low: Number(low) })) };
  });
  const held = () => editor.evaluate(element => (element as Editor).content!.layers.map(layer =>
    [layer.brightness_gradient, layer.unknown_type_low]));
  const menu = editor.getByLabel("Brightness type");
  for (const [index, shown] of ["Unified", "Gradient", "Unknown (1)", "Unknown (3)"].entries()) {
    await editor.getByRole("tab", { name: `Layer ${index + 1}`, exact: true }).tap();
    await expect(menu.locator("option:checked")).toHaveText(shown);
    await expect(menu.locator("option:enabled")).toHaveText(["Unified", "Gradient"]);
  }
  expect(await held()).toEqual([[false, 0], [true, 0], [false, 1], [true, 1]]);

  await menu.selectOption("Gradient");
  await expect(menu.locator("option")).toHaveText(["Unified", "Gradient"]);
  await editor.getByRole("tab", { name: "Layer 3", exact: true }).tap();
  await menu.selectOption("Unified");
  expect(await held()).toEqual([[false, 0], [true, 0], [false, 0], [true, 0]]);
});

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
    catalogue.palette!.sections = { names: ["Pole", "Base"], effects: catalogue.palette!.effects, start_effect: 1 };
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

test("a setting shows only on the styles that have it and is dropped when leaving them", async ({ page }) => {
  const context = page.getByTestId("custom-context");
  const editor = context.locator("govee-custom-effect-editor");
  await editor.evaluate(element => {
    const target = element as HTMLElementTagNameMap["govee-custom-effect-editor"];
    const flow = target.catalogue!.palette!.effects.find(effect => effect.family === 1)!;
    flow.styles = [{ id: "plain", label: "Plain", style: 1 }, { id: "cover", label: "Cover", style: 2 }];
    flow.settings = [{ name: "direction", label: "Direction", min: 1, max: 2, default: 2, options: ["Up", "Down"], styles: [2] }];
    target.content = { ...target.content!, style: 1 } as typeof target.content;
  });
  const direction = context.getByRole("combobox", { name: "Direction" });
  const style = context.getByRole("combobox", { name: "Style" });
  await expect(direction).toHaveCount(0);

  await style.selectOption("2");
  await direction.selectOption("1");
  const content = () => editor.evaluate(element => (element as HTMLElementTagNameMap["govee-custom-effect-editor"]).content);
  await expect.poll(content).toMatchObject({ style: 2, direction: 1 });

  await style.selectOption("1");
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

test("a layer template shows only its light's settings and sends each change", async ({ page }) => {
  const editor = page.locator("govee-advanced-effect-editor");
  await editor.evaluate(element => {
    const target = element as HTMLElementTagNameMap["govee-advanced-effect-editor"];
    target.templates = [{
      id: "template:native-diy:27", label: "Sparkle", category: "effects",
      settings: [
        { type: "colours", key: "Colours", label: "Embellishment color", minimum: 1, maximum: 8 },
        { type: "level", key: "Speed", label: "Speed", minimum: 200, maximum: 245 },
        { type: "interval", key: "Brightness", label: "Relative brightness interval", minimum: 0, maximum: 255 },
        { type: "choice", key: "Direction", label: "Direction", options: [{ value: "Clockwise", label: "Clockwise" }, { value: "Anticlockwise", label: "Counterclockwise" }] },
      ],
    }];
    target.addEventListener("content-changed", event => {
      target.content = (event as CustomEvent).detail.content;
      event.stopImmediatePropagation();
    }, { capture: true });
    target.content = {
      kind: "layered", preset_id: 27, layers: [],
      template: { name: "Sparkle", settings: { Colours: [[255, 0, 0]], Speed: 240, Brightness: [0, 255], Direction: "Clockwise" } },
    };
  });
  await expect(editor.getByRole("heading", { level: 3 })).toHaveText(["Embellishment color", "Relative brightness interval", "Direction"]);
  for (const [label, value] of [["Speed", "210"], ["Lowest", "20"], ["Highest", "90"]]) {
    const field = editor.getByRole("spinbutton", { name: label });
    await field.fill(value);
    await field.press("Tab");
  }
  await expect(editor.getByRole("spinbutton", { name: "Lowest" })).toHaveAttribute("max", "90");
  await editor.getByRole("button", { name: "Counterclockwise" }).click();
  expect(await editor.evaluate(element => (element as HTMLElementTagNameMap["govee-advanced-effect-editor"]).content))
    .toEqual({
      kind: "layered", preset_id: 27, layers: [],
      template: { name: "Sparkle", settings: { Colours: [[255, 0, 0]], Speed: 210, Brightness: [20, 90], Direction: "Anticlockwise" } },
    });
  await editor.evaluate(element => { (element as HTMLElementTagNameMap["govee-advanced-effect-editor"]).templates = []; });
  await expect(editor).toContainText("This light has no Sparkle template.");
});
