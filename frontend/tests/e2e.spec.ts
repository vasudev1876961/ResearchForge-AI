import { expect, test } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const SHOTS = path.resolve(
  path.dirname(fileURLToPath(import.meta.url)),
  "../../docs/phase10_2_9/screenshots/after"
);
fs.mkdirSync(SHOTS, { recursive: true });

test("phase 10.2.9 full redesign, blind privacy, status unity & screenshots", async ({ page }) => {
  const consoleErrors: string[] = [];
  const failedReqs: string[] = [];
  page.on("console", (m) => {
    if (m.type() === "error") consoleErrors.push(m.text());
  });
  page.on("response", (r) => {
    if (r.status() >= 400 && !r.url().includes("favicon")) {
      failedReqs.push(`${r.status()} ${r.url()}`);
    }
  });

  // 1. Home Dark & Light
  await page.goto("/");
  await expect(page.getByText("What would you like to research?")).toBeVisible();
  await page.screenshot({ path: path.join(SHOTS, "01_home_dark.png"), fullPage: true });
  await page.getByLabel("Toggle theme").click();
  await page.waitForTimeout(150);
  await page.screenshot({ path: path.join(SHOTS, "02_home_light.png"), fullPage: true });
  await page.getByLabel("Toggle theme").click();

  // 2. Dashboard
  await page.getByRole("link", { name: "Dashboard" }).click();
  await expect(page.getByText("Research Dashboard")).toBeVisible();
  await page.screenshot({ path: path.join(SHOTS, "03_dashboard_dark.png"), fullPage: true });

  // 3. Evidence Review — assert TRUE blind privacy (no prior revision leaked!)
  await page.getByRole("link", { name: "Evidence Review" }).click();
  await expect(page.getByText("Blind mode — prior decisions and weak labels are hidden.")).toBeVisible();
  await expect(page.getByText(/Prior revision #1:/)).toHaveCount(0);
  await page.screenshot({ path: path.join(SHOTS, "04_evidence_review_blind.png"), fullPage: true });

  // 4. Experiments — assert RECOVERED_VERIFIED / VERIFIED unity
  await page.getByRole("link", { name: "Experiments" }).click();
  await expect(page.getByText("Mean Macro F1 by Algorithm")).toBeVisible();
  await expect(page.getByText("RECOVERED_VERIFIED").first()).toBeVisible();
  await page.screenshot({ path: path.join(SHOTS, "05_experiments.png"), fullPage: true });

  // 5. Model Registry — human-readable names
  await page.getByRole("link", { name: "Model Registry" }).click();
  await expect(page.getByText("Training Duration Predictor").first()).toBeVisible();
  await page.screenshot({ path: path.join(SHOTS, "06_models.png"), fullPage: true });

  // 6. Datasets — SciFact overview
  await page.getByRole("link", { name: "Datasets" }).click();
  await expect(page.getByText("Binary Task A Ready")).toBeVisible();
  await page.screenshot({ path: path.join(SHOTS, "07_datasets.png"), fullPage: true });

  // 7. Knowledge Graph — relationship-aware clustered graph
  await page.getByRole("link", { name: "Knowledge Graph" }).click();
  await expect(page.locator(".react-flow")).toBeVisible();
  await page.waitForTimeout(400);
  await page.screenshot({ path: path.join(SHOTS, "08_knowledge_graph.png"), fullPage: true });

  // 8. Mobile 390x844
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/");
  await expect(page.getByText("What would you like to research?")).toBeVisible();
  await page.screenshot({ path: path.join(SHOTS, "09_home_mobile.png"), fullPage: true });

  expect(consoleErrors, `Console errors: ${consoleErrors.join("; ")}`).toEqual([]);
  expect(failedReqs, `Failed requests: ${failedReqs.join("; ")}`).toEqual([]);
});
