import { test, expect } from "@playwright/test";
import { PDFDocument, StandardFonts } from "pdf-lib";
import { readFile } from "node:fs/promises";

for (const [id, name, ext] of [
  ["pdf-docx", "PDF to Word", "docx"],
  ["pdf-pptx", "PDF to PowerPoint", "pptx"],
  ["pdf-xlsx", "PDF to Excel", "xlsx"],
  ["csv-xlsx", "CSV to Excel", "xlsx"],
]) {
  test(name, async ({ page }) => {
    await page.goto("/");
    await page
      .locator("nav")
      .getByRole("link", { name, exact: true })
      .first()
      .click();
    await expect(
      page.getByRole("heading", { name, exact: true }),
    ).toBeVisible();
    const pdf = await PDFDocument.create();
    const font = await pdf.embedFont(StandardFonts.Helvetica);
    pdf.addPage().drawText("Apple          42", { x: 60, y: 600, font });
    const input =
      id === "csv-xlsx"
        ? {
            name: "rows.csv",
            mimeType: "text/csv",
            buffer: Buffer.from("value,number\nApple,42"),
          }
        : {
            name: "data.pdf",
            mimeType: "application/pdf",
            buffer: Buffer.from(await pdf.save()),
          };
    await page.locator("input[type=file]").setInputFiles(input);
    await page.getByRole("button", { name, exact: true }).click();
    const link = page.getByRole("link", {
      name: "Download " + ext.toUpperCase(),
    });
    await expect(link).toBeVisible({ timeout: 20000 });
    const wait = page.waitForEvent("download");
    await link.click();
    const file = await wait;
    expect(file.suggestedFilename()).toBe("dockit-" + id + "." + ext);
    const data = await readFile(await file.path());
    expect(data.subarray(0, 2).toString()).toBe("PK");
    expect(
      data.includes(
        Buffer.from(
          {
            docx: "word/document.xml",
            xlsx: "xl/workbook.xml",
            pptx: "ppt/presentation.xml",
          }[ext]!,
        ),
      ),
    ).toBeTruthy();
    await page.getByRole("button", { name: "Delete files" }).click();
    await expect(link).toBeHidden();
  });
}
