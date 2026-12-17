import { test, expect, type Page } from "@playwright/test";
import { PDFDocument, StandardFonts } from "pdf-lib";
import { readFile } from "node:fs/promises";

async function openTool(page: Page, name: string, count = 1, source?: Buffer) {
  await page.goto("/");
  await page.getByRole("link", { name, exact: true }).click();
  await expect(page.getByRole("heading", { name, exact: true })).toBeVisible();
  const doc = await PDFDocument.create();
  const font = await doc.embedFont(StandardFonts.Helvetica);
  doc.addPage([300, 200]).drawText("Secret text", { x: 10, y: 160, font });
  doc.addPage([300, 200]);
  const buffer = source ?? Buffer.from(await doc.save());
  const file = { name: "input.pdf", mimeType: "application/pdf", buffer };
  await page
    .locator('input[type="file"]')
    .setInputFiles(Array(count).fill(file));
}
async function download(page: Page, name: string) {
  await page.getByRole("button", { name, exact: true }).click();
  const link = page.getByRole("link", { name: "Download PDF" });
  await expect(link).toBeVisible({ timeout: 20000 });
  const pending = page.waitForEvent("download");
  await link.click();
  const file = await pending;
  const data = await readFile(await file.path());
  await page.getByRole("button", { name: "Delete files" }).click();
  await expect(link).toBeHidden();
  return data;
}

test("Protect and unlock PDF", async ({ page }) => {
  await openTool(page, "Protect PDF");
  const secret = "Café sample 427!";
  await page.getByLabel("New password").fill(secret);
  await page.getByLabel("Confirm password").fill("different");
  await page.getByRole("button", { name: "Protect PDF" }).click();
  await expect(page.getByRole("alert")).toContainText("do not match");
  await page.getByLabel("Confirm password").fill(secret);
  const encrypted = await download(page, "Protect PDF");
  expect(encrypted.includes(Buffer.from("/Encrypt"))).toBe(true);
  expect(encrypted.includes(Buffer.from(secret))).toBe(false);
  await openTool(page, "Unlock PDF", 1, encrypted);
  await page.getByLabel("Current password").fill("wrong");
  await page.getByRole("button", { name: "Unlock PDF" }).click();
  await expect(page.getByRole("alert")).toContainText("Incorrect", {
    timeout: 12000,
  });
  await page.getByLabel("Current password").fill(secret);
  const restored = await download(page, "Unlock PDF");
  expect((await PDFDocument.load(restored)).getPageCount()).toBe(2);
});

test("Compare PDFs", async ({ page }) => {
  await openTool(page, "Compare PDFs", 2);
  const report = await PDFDocument.load(await download(page, "Compare PDFs"));
  expect(report.getPageCount()).toBe(2);
  expect(report.getPage(0).getWidth()).toBe(900);
});

async function stroke(page: Page, label: string) {
  const surface = page.getByLabel(label, { exact: true });
  await expect(surface).toBeVisible({ timeout: 10000 });
  await surface.scrollIntoViewIfNeeded();
  const bounds = (await surface.boundingBox())!;
  await page.mouse.move(
    bounds.x + bounds.width * 0.02,
    bounds.y + bounds.height * 0.02,
  );
  await page.mouse.down();
  await page.mouse.move(
    bounds.x + bounds.width * 0.75,
    bounds.y + bounds.height * 0.35,
    { steps: 8 },
  );
  await page.mouse.up();
}

test("Redact areas on multiple pages", async ({ page }) => {
  await openTool(page, "Redact PDF");
  await stroke(page, "Placement area");
  await expect(page.getByText(/1 marked/)).toBeVisible();
  await page.getByRole("button", { name: "Next page" }).click();
  await page.getByText("Place by coordinates").click();
  await page.getByRole("button", { name: "Place on page 2" }).click();
  await expect(page.getByText(/2 marked/)).toBeVisible();
  const doc = await PDFDocument.load(await download(page, "Redact PDF"));
  expect(doc.getPageCount()).toBe(2);
  expect(doc.getPage(0).node.Resources()?.toString()).toContain("PageImage");
});

for (const mode of ["Type", "Draw"]) {
  test("Sign PDF · " + mode, async ({ page }) => {
    await openTool(page, "Sign PDF");
    if (mode === "Type")
      await page.getByLabel("Signature text").fill("Alex Morgan");
    else {
      await page.getByRole("button", { name: "Draw", exact: true }).click();
      await stroke(page, "Signature pad");
    }
    await page.getByRole("button", { name: "Next page" }).click();
    await stroke(page, "Placement area");
    await expect(page.getByText("Signature on page 2")).toBeVisible();
    const doc = await PDFDocument.load(await download(page, "Sign PDF"));
    expect(doc.getPageCount()).toBe(2);
    expect(doc.getPage(1).node.Resources()?.toString()).toContain("XObject");
  });
}
