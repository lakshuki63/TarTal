import { expect, test, type Page } from "@playwright/test";

const CLIP = "../tests/fixtures/golden.wav";

async function openTab(page: Page): Promise<void> {
  await page.goto("/");
  await page.locator("input[type=file]").setInputFiles(CLIP);
  await page.getByRole("button", { name: "Make my tab" }).click();
  await expect(page).toHaveURL(/\/jobs\//);
  await expect(page.getByTestId("tab").locator("svg").first()).toBeVisible({ timeout: 40_000 });
}

/** The tab the page is asking for, seen from outside: the last answer of /tab. */
async function nextTab(
  page: Page,
  act: () => Promise<unknown>,
): Promise<{ url: string; tex: string }> {
  const answer = page.waitForResponse((r) => r.url().includes("/tab?") && r.ok());
  await act();
  const r = await answer;
  return { url: r.url(), tex: ((await r.json()) as { alphatex: string }).alphatex };
}

test("upload, follow the progress, play, change level and hand, download", async ({ page }) => {
  const problems: string[] = [];
  page.on("pageerror", (e) => problems.push(e.message));
  page.on("console", (m) => m.type() === "error" && problems.push(m.text()));

  await openTab(page);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("golden");
  expect(await page.evaluate(() => window.scrollY)).toBe(0);

  // It plays: the button turns into Pause and the cursor moves.
  const player = page.getByRole("group", { name: "Player" });
  await player.getByRole("button", { name: "Play" }).click();
  await expect(player.getByRole("button", { name: "Pause" })).toBeVisible();
  const cursor = page.locator(".at-cursor-beat");
  const before = await cursor.boundingBox();
  await expect.poll(async () => (await cursor.boundingBox())?.x).not.toBe(before?.x);
  await player.getByRole("button", { name: "Pause" }).click();

  // The capo found for the first tab is kept, so a new level is quick.
  const started = Date.now();
  const five = await nextTab(page, () =>
    page.getByRole("radio", { name: /Level 5/ }).check({ force: true }),
  );
  expect(Date.now() - started).toBeLessThan(2000);
  expect(five.url).toMatch(/level=5.*capo=\d/);

  await page.getByText("Hand, guitar and capo").click();
  const span = page.getByRole("slider", { name: "Hand span" });
  const wide = await nextTab(page, () => span.fill("120"));
  const small = await nextTab(page, () => span.fill("60"));
  expect(small.tex).not.toBe(wide.tex);

  await player.getByLabel("Practise").selectOption({ index: 1 });
  await expect(player.getByLabel("Loop")).toBeChecked();

  const download = page.waitForEvent("download");
  await page.getByRole("link", { name: "MIDI" }).click();
  expect((await download).suggestedFilename()).toBe("tab.mid");
  expect(problems).toEqual([]);
});

test("a reload keeps the song, and another browser cannot open it", async ({ page, browser }) => {
  await openTab(page);
  await page.reload();
  await expect(page.getByTestId("tab").locator("svg").first()).toBeVisible();

  const stranger = await (await browser.newContext()).newPage();
  await stranger.goto(page.url());
  await expect(stranger.getByRole("alert").first()).toContainText("You do not have access");
});

test("files that are not songs are refused with a reason", async ({ page }) => {
  await page.goto("/");
  const input = page.locator("input[type=file]");
  await input.setInputFiles({
    name: "notes.txt",
    mimeType: "text/plain",
    buffer: Buffer.from("x"),
  });
  await expect(page.getByRole("alert").first()).toContainText("doesn't look like a song");
  await input.setInputFiles({ name: "fake.mp3", mimeType: "audio/mpeg", buffer: Buffer.from("x") });
  await page.getByRole("button", { name: "Make my tab" }).click();
  await expect(page.getByRole("alert").first()).toContainText("could not read this file as audio");
});

test("the measured span is used for the tab", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("link", { name: "Measure my hand" }).click();
  await page.getByRole("radio", { name: /Frets 1 and 5/ }).check({ force: true });
  await page.getByRole("button", { name: "Use 126 mm" }).click();
  await expect(page).toHaveURL(/\/$/);
  await expect(page.locator("output")).toHaveText("126 mm");
});
