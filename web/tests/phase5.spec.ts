import { test, expect } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";
import { PDFDocument } from "pdf-lib";
import { readFile } from "node:fs/promises";

test("Search by keyboard and explain missing configuration", async ({
  page,
}) => {
  await page.route("**/api/tools", async (route) => {
    const response = await route.fetch();
    await route.fulfill({
      response,
      json: { ...(await response.json()), aiConfigured: false },
    });
  });
  await page.goto("/");
  await page.getByRole("button", { name: "Search tools" }).waitFor();
  await page.keyboard.press("Control+k");
  await page.getByRole("searchbox").fill("Ask a PDF");
  await page.keyboard.press("ArrowDown");
  await page.keyboard.press("Enter");
  await expect(page.getByText(/AI is not configured/)).toBeVisible();
  await expect(page.locator('input[type="file"]')).toHaveCount(0);
});

for (const [id, name] of [
  ["summarize", "Summarize PDF"],
  ["translate", "Translate PDF"],
  ["ask", "Ask a PDF"],
]) {
  test(name + " consent and safe text download", async ({ page }) => {
    test.skip(
      process.env.DOCKIT_FIXTURE !== "1",
      "Only the offline model fixture may receive test jobs",
    );
    await page.goto("/#" + id);
    await expect(
      page.getByRole("complementary", { name: "AI and privacy" }),
    ).toContainText("OpenAI");
    const pdf = await PDFDocument.create();
    pdf.addPage().drawText("Synthetic example");
    await page
      .locator('input[type="file"]')
      .setInputFiles({
        name: "test.pdf",
        mimeType: "application/pdf",
        buffer: Buffer.from(await pdf.save()),
      });
    if (id === "ask")
      await page.getByLabel("Your question").fill("What is this?");
    if (id === "translate")
      await page.locator("article select").selectOption("Hindi");
    const button = page.getByRole("button", { name, exact: true });
    await expect(button).toBeDisabled();
    await page.getByRole("checkbox").check();
    await button.click();
    const result = page.getByRole("region", { name: "AI result" });
    await expect(result).toContainText(
      "Fixture " + id + " Synthetic example <script>bad()</script>",
      { timeout: 18000 },
    );
    await expect(result.locator("script")).toHaveCount(0);
    const pending = page.waitForEvent("download");
    await page.getByRole("link", { name: "Download TXT" }).click();
    expect((await readFile(await (await pending).path(), "utf8")).trim()).toBe(
      (await result.textContent())?.trim(),
    );
    await page.getByRole("button", { name: "Delete files" }).click();
    await expect(page.locator('input[type="file"]')).toBeVisible();
  });
}

test("WCAG A and AA automated checks in light and dark themes", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByRole("heading", { name: "Merge PDF", exact: true }).waitFor();
  async function audit() {
    const { violations } = await new AxeBuilder({ page })
      .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
      .analyze();
    expect
      .soft(
        violations.map((v) => [
          v.id,
          v.nodes.slice(0, 3).map((n) => [n.target, n.failureSummary]),
        ]),
      )
      .toEqual([]);
  }
  await audit();
  await page.getByRole("button", { name: "Toggle color theme" }).click();
  await page.setViewportSize({ width: 375, height: 812 });
  await page.goto("/#ask");
  await page.getByRole("heading", { name: "Ask a PDF" }).waitFor();
  await audit();
  await page.getByRole("button", { name: "Search tools" }).click();
  await audit();
});
