import { expect, test, type Page } from "@playwright/test";

const preview = (page: Page) => page.getByRole("region", { name: "Rack preview" });
const metrics = (page: Page) => page.locator(".metrics");
const ready = (page: Page) => expect(preview(page).getByRole("status")).toHaveText("Ready", { timeout: 15_000 });
const set = async (page: Page, name: string, value: string) => {
  const input = page.getByRole("spinbutton", { name, exact: true });
  await input.fill(value);
  await input.press("Tab");
};

test("default twelve-tote rack renders, changes camera and rotates", async ({ page, isMobile }, testInfo) => {
  await page.goto("/");
  await ready(page);
  const canvas = preview(page).locator("canvas");
  await expect(canvas).toBeVisible();
  await expect(metrics(page)).toContainText("69 5/16");
  await expect(metrics(page)).toContainText("71 13/16");
  await expect(metrics(page)).toContainText("12");
  await preview(page).getByRole("button", { name: "Front" }).click();
  await preview(page).getByRole("button", { name: "Orthographic camera" }).click();
  await expect(preview(page).getByRole("button", { name: "Orthographic camera" })).toHaveAttribute("aria-pressed", "true");
  await preview(page).getByRole("button", { name: "Isometric" }).click();
  await preview(page).getByRole("button", { name: "Fit to screen" }).click();
  await canvas.scrollIntoViewIfNeeded();
  const box = (await canvas.boundingBox())!;
  const x = Math.round(box.x + box.width * 0.45);
  const y = Math.round(box.y + box.height * 0.45);
  const before = await canvas.screenshot();
  if (isMobile) {
    const session = await page.context().newCDPSession(page);
    await session.send("Input.dispatchTouchEvent", { type: "touchStart", touchPoints: [{ x, y }] });
    for (let i = 1; i <= 5; i++) {
      await session.send("Input.dispatchTouchEvent", { type: "touchMove", touchPoints: [{ x: x + i * 14, y: y + i * 5 }] });
    }
    await session.send("Input.dispatchTouchEvent", { type: "touchEnd", touchPoints: [] });
  } else {
    await page.mouse.move(x, y);
    await page.mouse.down();
    await page.mouse.move(x + 90, y + 30, { steps: 8 });
    await page.mouse.up();
  }
  await expect.poll(async () => Buffer.compare(before, await canvas.screenshot())).not.toBe(0);
  await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  if (process.env.RACKSMITH_QA_SCREENSHOTS) {
    await preview(page).getByRole("button", { name: "Fit to screen" }).click();
    await page.evaluate(() => window.scrollTo(0, 0));
    await page.screenshot({ path: testInfo.outputPath("configurator.png"), fullPage: true });
  }
});

test("changing from HDX 27 to 57 regenerates after quantity and depth update", async ({ page }) => {
  await page.goto("/");
  await ready(page);
  await page.getByLabel("Tote preset").selectOption("57");
  await expect(preview(page)).toContainText("exceed the available depth");
  await set(page, "Tote quantity", "6");
  await set(page, "Depth", "51");
  await ready(page);
  await expect(metrics(page)).toContainText("47 7/8");
  await expect(metrics(page)).toContainText("6");
  await expect(preview(page).locator("canvas")).toBeVisible();
});

test("mixed rack, shelves, workbench, shopping and downloads", async ({ page }) => {
  await page.goto("/");
  await ready(page);
  await set(page, "Tote quantity", "6");
  await page.getByRole("button", { name: "Mixed", exact: true }).click();
  await ready(page);
  await expect(page.getByRole("cell", { name: "Shelf panel", exact: true }).first()).toBeVisible();
  await page.getByRole("button", { name: "Shelves", exact: true }).click();
  await ready(page);
  await expect(metrics(page)).toContainText("Shelves");
  await set(page, "Shelves per bay", "2");
  await page.locator("summary").filter({ hasText: "Workbench" }).click();
  await page.getByLabel("Include plywood worktop").check();
  await ready(page);
  await expect(metrics(page)).toContainText("36″");
  await expect(page.getByRole("cell", { name: "Workbench panel", exact: true })).toBeVisible();
  const plans = page.getByRole("region", { name: "Build plans" });
  await plans.getByRole("button", { name: "Plywood", exact: true }).click();
  await expect(plans.getByRole("heading", { name: "Plywood cutting plan" })).toBeVisible();
  await plans.locator(".sheet button").first().click();
  await expect(plans.getByText("Starts at", { exact: false }).first()).toBeVisible();
  await plans.getByRole("button", { name: "Downloads", exact: true }).click();
  const pdfDownload = page.waitForEvent("download");
  await plans.getByRole("button", { name: "Construction PDF" }).click();
  expect((await pdfDownload).suggestedFilename()).toBe("racksmith-construction-plans.pdf");
  const jsonDownload = page.waitForEvent("download");
  await page.getByRole("button", { name: "Save design" }).click();
  const saved = await jsonDownload;
  expect(saved.suggestedFilename()).toBe("racksmith-design.json");
  await page.getByRole("button", { name: "Totes", exact: true }).first().click();
  await page.locator('input[type="file"]').setInputFiles(await saved.path());
  await ready(page);
  await expect(metrics(page)).toContainText("Shelves");
});

test("invalid and tiny saw kerf entries keep the cutting controls usable", async ({ page }) => {
  await page.goto("/");
  await ready(page);
  const plans = page.getByRole("region", { name: "Build plans" });
  await plans.getByRole("button", { name: "Lumber", exact: true }).click();
  const kerf = plans.getByRole("spinbutton", { name: "Saw kerf", exact: true });
  await expect(plans.locator(".board-strip").first()).toBeVisible();
  await kerf.fill("-0.01");
  await expect(plans.getByText("Still using 0.125 in.", { exact: false })).toBeVisible();
  await expect(plans.locator(".board-strip").first()).toBeVisible();
  await ready(page);
  await kerf.press("Tab");
  await expect(kerf).toHaveValue("0.125");

  const recalculated = page.waitForResponse((response) => response.url().endsWith("/v1/materials") &&
    response.request().postDataJSON()?.stock.kerf === 0.007);
  await kerf.fill("0.007");
  expect((await recalculated).ok()).toBe(true);
  await expect(kerf).toBeFocused();
  await expect(kerf).toHaveValue("0.007");
  await plans.getByRole("button", { name: "Plywood", exact: true }).click();
  await expect(kerf).toHaveValue("0.007");

  await set(page, "Depth", "12");
  await expect(preview(page)).toContainText("exceed the available depth");
  await expect(kerf).toBeVisible();
  await preview(page).getByRole("button", { name: "Restore last working design" }).click();
  await ready(page);
  await expect(page.getByRole("spinbutton", { name: "Depth", exact: true })).toHaveValue("36");
  await expect(kerf).toHaveValue("0.007");
});

test("the default worktop fits storage and can refit at a lower workbench height", async ({ page }) => {
  await page.goto("/");
  await ready(page);
  await page.locator("summary").filter({ hasText: "Workbench" }).click();
  await page.getByLabel("Include plywood worktop").check();
  const refit = page.getByRole("button", { name: "Refit worktop" });
  await expect(refit).toBeVisible();
  await ready(page);
  await expect(metrics(page)).toContainText("12");
  await expect(metrics(page)).toContainText("34″");
  await expect(page.getByRole("cell", { name: "Workbench panel", exact: true })).toBeVisible();
  await set(page, "Finished height", "18");
  await expect(preview(page)).toContainText("No layout fits this space");
  await refit.click();
  await ready(page);
  await page.getByRole("button", { name: "Fit a lower bench" }).click();
  await expect(page.getByRole("spinbutton", { name: "Finished height", exact: true })).toHaveValue("36");
  await ready(page);
  await expect(page.getByText("This space fits 4 of the 12 requested totes.")).toBeVisible();
});

test("workbench fitting offers a lower-capacity option after the original fit fails", async ({ page }) => {
  await page.goto("/");
  await ready(page);
  await set(page, "Width", "40");
  await expect(preview(page)).toContainText("No layout fits this space");
  await page.locator("summary").filter({ hasText: "Workbench" }).click();
  await page.getByLabel("Include plywood worktop").click();
  const lower = page.getByRole("button", { name: "Fit a lower bench" });
  await expect(lower).toBeVisible();
  await lower.click();
  await ready(page);
  await expect(page.getByText("This space fits 1 of the 12 requested totes.")).toBeVisible();
});

test("mixed shelving follows the tote depth and can be made shallower", async ({ page }) => {
  await page.goto("/");
  await ready(page);
  await set(page, "Tote quantity", "6");
  await page.getByRole("button", { name: "Mixed", exact: true }).click();
  const shelfDepth = page.getByRole("spinbutton", { name: "Shelf depth", exact: true });
  const shelfPanel = page.getByRole("row").filter({ has: page.getByRole("cell", { name: "Shelf panel", exact: true }) }).first();
  await expect(shelfDepth).toHaveAttribute("placeholder", "28.5");
  await expect(shelfPanel).toContainText("28 1/2″");
  await set(page, "Shelf depth", "16");
  await expect(shelfPanel).toContainText("16″");
  await page.getByRole("combobox", { name: "Opening", exact: true }).selectOption("long");
  await expect(shelfDepth).toHaveAttribute("max", "19.6");
  await expect(shelfDepth).toHaveValue("16");
  await page.getByRole("button", { name: "Match tote depth", exact: true }).click();
  await expect(shelfDepth).toHaveAttribute("placeholder", "19.6");
  await expect(shelfPanel).toContainText("19 5/8″");
});
