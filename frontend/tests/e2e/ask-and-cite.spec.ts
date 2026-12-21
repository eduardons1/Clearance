import { expect, test } from "@playwright/test";

// One run = one new document: a unique name and code keep it from matching an earlier
// upload (duplicates are deduplicated) or another document's text.
const run = Date.now();
const title = `e2e-parking-${run}`;
const code = `PARK-${run}`;
const fact = "Every employee gets 3 parking passes per month";
const markdown = `# Parking Policy

## Monthly passes

${fact} at the Riverside office. Reference ${code}.
`;
const question = "How many parking passes does every employee get per month?";
const username = process.env.E2E_USERNAME ?? "director";
const password = process.env.E2E_PASSWORD ?? "correct-horse-battery";

test("upload, ask, and open the cited passage", async ({ page }) => {
  // any console error or uncaught exception fails the run, not only broken assertions
  const errors: string[] = [];
  page.on("console", (message) => {
    if (message.type() === "error") errors.push(message.text());
  });
  page.on("pageerror", (error) => errors.push(error.message));

  await page.goto("/login");
  await page.getByLabel("Username").fill(username);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("link", { name: "Documents" })).toBeVisible();

  await page.getByRole("link", { name: "Documents" }).click();
  await page.getByRole("button", { name: "Upload document" }).click();
  await page.locator('input[type="file"]').setInputFiles({
    name: `${title}.md`,
    mimeType: "text/markdown",
    buffer: Buffer.from(markdown),
  });
  await page.getByRole("checkbox", { name: "All employees" }).check();
  const uploaded = page.waitForResponse(
    (r) => r.request().method() === "POST" && r.url().endsWith("/api/documents"),
  );
  await page.getByRole("button", { name: "Send", exact: true }).click();
  const { id } = await (await uploaded).json();

  try {
    const row = page.getByRole("row", { name: new RegExp(title) });
    await expect(row).toContainText("Ready", { timeout: 2 * 60 * 1000 });

    await page.getByRole("link", { name: "Chat" }).click();
    await page.getByPlaceholder("Ask Clearance").fill(question);
    await page.getByRole("button", { name: "Send" }).click();

    // the chip appears once the answer is done and its citations are verified
    const chip = page.getByTitle(title).first();
    await expect(chip).toBeVisible({ timeout: 4 * 60 * 1000 });
    await chip.click();

    const panel = page.getByRole("complementary");
    await expect(panel.getByRole("heading", { name: title })).toBeVisible();
    await expect(panel.locator("mark")).toContainText(code);
  } finally {
    // soft: reported next to any earlier failure instead of hiding it
    expect.soft(errors, "browser console errors").toEqual([]);
    // leave the stack as it was, through the API: the page may be broken at this point
    const deleted = await page.request.delete(`/api/documents/${id}`);
    expect(deleted.status()).toBe(204);
  }
});
