import { expect, test } from "@playwright/test";

for (const width of [1440, 390]) {
  test(`walkthrough music plays and pauses at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 1000 });
    await page.goto("/how");
    const audio = page.locator("audio");
    await expect(audio).toHaveJSProperty("paused", true);
    await page.getByRole("button", { name: "Play walkthrough" }).click();
    await expect(audio).toHaveJSProperty("paused", false);
    await expect
      .poll(() => audio.evaluate((el: HTMLAudioElement) => el.currentTime))
      .toBeGreaterThan(0);
    expect(
      await audio.evaluate((el: HTMLAudioElement) => el.duration),
    ).toBeCloseTo(45, 0);
    await page.getByRole("button", { name: "Mute music" }).click();
    await expect(audio).toHaveJSProperty("muted", true);
    await expect(audio).toHaveJSProperty("paused", true);
    await page.getByRole("button", { name: "Enable music" }).click();
    await expect(audio).toHaveJSProperty("muted", false);
    await expect(audio).toHaveJSProperty("paused", false);
    await page.getByRole("button", { name: "Pause walkthrough" }).click();
    await expect(audio).toHaveJSProperty("paused", true);
    await page.getByRole("button", { name: "Play walkthrough" }).click();
    await expect(audio).toHaveJSProperty("paused", false);
    await page.getByRole("button", { name: "Next", exact: true }).click();
    await expect(audio).toHaveJSProperty("paused", true);
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= window.innerWidth,
      ),
    ).toBe(true);
    await page.screenshot({
      path: `/private/tmp/agora-how-audio-${width}.png`,
      fullPage: true,
    });
    await page.getByRole("button", { name: "Play walkthrough" }).click();
    await expect(audio).toHaveJSProperty("paused", false);
    const track = await audio.elementHandle();
    await page.getByRole("link", { name: "Start practising" }).click();
    expect(await track!.evaluate((el: HTMLAudioElement) => el.paused)).toBe(
      true,
    );
  });
}
