import { expect, test } from "@playwright/test";
import path from "node:path";
import { fileURLToPath } from "node:url";

const SHOTS = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../../docs/phase10_2_8/screenshots");

test("full multi-page smoke, zero console errors, screenshots", async ({ page }) => {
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

  // 1. Home (Dark Mode, 1366x768)
  await page.goto("/");
  await expect(page.getByText("What would you like to investigate?")).toBeVisible();
  await expect(page.getByText("204", { exact: true })).toBeVisible();
  await page.screenshot({ path: path.join(SHOTS, "01_home_dark.png"), fullPage: true });

  // 2. Light Mode toggle
  await page.getByLabel("Toggle theme").click();
  await page.waitForTimeout(150);
  await page.screenshot({ path: path.join(SHOTS, "02_home_light.png"), fullPage: true });
  await page.getByLabel("Toggle theme").click(); // back to dark

  // 3. Evidence Review (Blind + Mode B Assisted — do NOT save any annotation!)
  await page.getByRole("link", { name: "Evidence Review" }).click();
  await expect(page.getByText("Mode A · Blind")).toBeVisible();
  await page.screenshot({ path: path.join(SHOTS, "03_evidence_review.png"), fullPage: true });
  await page.getByRole("button", { name: /Reveal Assistance/i }).click();
  await expect(page.getByText("Mode B · Assisted")).toBeVisible();
  await page.screenshot({ path: path.join(SHOTS, "04_evidence_assisted.png"), fullPage: true });

  // 4. Experiments (TanStack Table + Recharts)
  await page.getByRole("link", { name: "Experiments" }).click();
  await expect(page.getByText("Mean Macro F1 by Algorithm")).toBeVisible();
  await page.screenshot({ path: path.join(SHOTS, "05_experiments.png"), fullPage: true });

  // 5. Model Registry
  await page.getByRole("link", { name: "Model Registry" }).click();
  await expect(page.getByText("p1024-predictor-train-seconds-rf-100")).toBeVisible();
  await page.screenshot({ path: path.join(SHOTS, "06_models.png"), fullPage: true });

  // 6. Datasets
  await page.getByRole("link", { name: "Datasets" }).click();
  await expect(page.getByText("SciFact Verifier Dataset v2")).toBeVisible();
  await page.screenshot({ path: path.join(SHOTS, "07_datasets.png"), fullPage: true });

  // 7. Research Memory
  await page.getByRole("link", { name: "Research Memory" }).click();
  await expect(page.getByText("45 persistent SQLite memory records")).toBeVisible();

  // 8. Knowledge Graph (React Flow)
  await page.getByRole("link", { name: "Knowledge Graph" }).click();
  await expect(page.locator(".react-flow")).toBeVisible();
  await page.waitForTimeout(400);
  await page.screenshot({ path: path.join(SHOTS, "08_knowledge_graph.png"), fullPage: true });

  // 9. Sandbox & Settings
  await page.getByRole("link", { name: "Sandbox & Settings" }).click();
  await expect(page.getByText("Docker Sandbox Readiness")).toBeVisible();
  await page.screenshot({ path: path.join(SHOTS, "09_settings.png"), fullPage: true });

  // 10. Mobile viewport (390x844)
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/");
  await expect(page.getByText("What would you like to investigate?")).toBeVisible();
  await page.screenshot({ path: path.join(SHOTS, "10_home_mobile.png"), fullPage: true });

  expect(consoleErrors, `Console errors: ${consoleErrors.join("; ")}`).toEqual([]);
  expect(failedReqs, `Failed requests: ${failedReqs.join("; ")}`).toEqual([]);
});
