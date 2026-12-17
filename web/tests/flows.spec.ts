import { test, expect } from "@playwright/test";
import { PDFDocument } from "pdf-lib";
import { readFile } from "node:fs/promises";

for (const name of [
  "Merge PDF",
  "Split PDF",
  "Compress PDF",
  "JPG to PDF",
  "PDF to JPG",
]) {
  test(name, async ({ page }) => {
    await page.goto("/");
    await page.getByRole("link", { name, exact: true }).click();
    await expect(
      page.getByRole("heading", { name, exact: true }),
    ).toBeVisible();
    const pdf = await PDFDocument.create();
    pdf.addPage([180, 200]);
    const jpg = name === "JPG to PDF";
    const buffer = jpg
      ? await page.screenshot({ type: "jpeg" })
      : Buffer.from(await pdf.save());
    const file = {
      name: jpg ? "test.jpg" : "test.pdf",
      mimeType: jpg ? "image/jpeg" : "application/pdf",
      buffer,
    };
    await page
      .locator('input[type="file"]')
      .setInputFiles(name === "Merge PDF" ? [file, file] : [file]);
    await page.getByRole("button", { name, exact: true }).click();
    const link = page.getByRole("link", { name: /Download/ });
    await expect(link).toBeVisible({ timeout: 20000 });
    const pending = page.waitForEvent("download");
    await link.click();
    const download = await pending;
    const result = await readFile(await download.path());
    if (name === "Split PDF" || name === "PDF to JPG")
      expect(result.subarray(0, 2).toString()).toBe("PK");
    else
      expect((await PDFDocument.load(result)).getPageCount()).toBe(
        name === "Merge PDF" ? 2 : 1,
      );
    await page.getByRole("button", { name: "Delete files" }).click();
    await expect(link).toBeHidden();
  });
}
