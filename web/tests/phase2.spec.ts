import { test, expect } from "@playwright/test";
import { PDFDocument } from "pdf-lib";
import { readFile } from "node:fs/promises";

for (const [id, name] of [
  ["reorder", "Reorder pages"],
  ["watermark", "Add watermark"],
  ["metadata", "Edit metadata"],
  ["scan", "Scan to PDF"],
  ["resize-image", "Resize image"],
]) {
  test(name, async ({ page }) => {
    const mobile = id === "resize-image";
    if (mobile) await page.setViewportSize({ width: 390, height: 780 });
    await page.goto("/");
    if (mobile) await page.getByLabel("Choose a tool").selectOption(id);
    else await page.getByRole("link", { name, exact: true }).click();
    await expect(
      page.getByRole("heading", { name, exact: true }),
    ).toBeVisible();
    const doc = await PDFDocument.create();
    doc.addPage([180, 240]);
    doc.addPage([200, 240]);
    const pdf = {
      name: "pages.pdf",
      mimeType: "application/pdf",
      buffer: Buffer.from(await doc.save()),
    };
    const png = {
      name: "picture.png",
      mimeType: "image/png",
      buffer: await page.screenshot(),
    };
    const input = page.locator('input[type="file"]');
    await input.setInputFiles(mobile ? png : id === "scan" ? [png, png] : pdf);
    if (id === "reorder") await page.getByLabel(/Pages, e.g./).fill("2,1");
    if (id === "watermark") await input.setInputFiles(png);
    if (id === "metadata") await page.getByLabel("Title").fill("Résumé");
    if (mobile) await page.getByLabel("Width (px)").fill("100");
    await page.getByRole("button", { name, exact: true }).click();
    const link = page.getByRole("link", { name: /Download/ });
    await expect(link).toBeVisible({ timeout: 20000 });
    const waiting = page.waitForEvent("download");
    await link.click();
    const download = await waiting;
    const bytes = await readFile(await download.path());
    if (mobile) {
      expect(download.suggestedFilename()).toContain(".png");
      expect(bytes.readUInt32BE(16)).toBe(100);
    } else {
      const output = await PDFDocument.load(bytes);
      expect(output.getPageCount()).toBe(2);
      if (id === "reorder") expect(output.getPages()[0].getWidth()).toBe(200);
      if (id === "metadata") expect(output.getTitle()).toBe("Résumé");
    }
    await page.getByRole("button", { name: "Delete files" }).click();
    await expect(link).toBeHidden();
  });
}
