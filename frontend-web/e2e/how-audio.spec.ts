import { expect, test } from "@playwright/test";

for (const width of [1440, 390]) {
  test(`video and embedded music play, pause and seek together at ${width}px`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height: 1000 });
    await page.goto("/how");
    const video = page.locator("video");
    await expect(video).toHaveJSProperty("paused", true);
    await expect(video).toHaveJSProperty("muted", false);
    // Clicking the native player is a real user gesture that permits audio.
    await video.click({
      position: { x: 28, y: (await video.boundingBox())!.height - 28 },
    });
    await expect(video).toHaveJSProperty("paused", false);
    await expect
      .poll(() => video.evaluate((el: HTMLVideoElement) => el.currentTime))
      .toBeGreaterThan(0);
    await expect
      .poll(() =>
        video.evaluate(
          (el) =>
            (el as HTMLVideoElement & { webkitAudioDecodedByteCount: number })
              .webkitAudioDecodedByteCount,
        ),
      )
      .toBeGreaterThan(0);
    await video.evaluate((el: HTMLVideoElement) => el.pause());
    const time = await video.evaluate((el: HTMLVideoElement) => el.currentTime);
    await page.waitForTimeout(300);
    expect(await video.evaluate((el: HTMLVideoElement) => el.currentTime)).toBe(
      time,
    );
    await video.evaluate((el: HTMLVideoElement) => {
      el.currentTime = el.duration - 3;
      el.muted = true;
    });
    await video.evaluate((el: HTMLVideoElement) => el.play());
    await expect(video).toHaveJSProperty("muted", true);
    await expect(video).toHaveJSProperty("ended", true, { timeout: 8000 });
    // Restart playback, then verify that leaving the route stops the media.
    await video.evaluate((el: HTMLVideoElement) => {
      el.currentTime = 0;
      el.muted = false;
    });
    await video.evaluate((el: HTMLVideoElement) => el.play());
    const handle = await video.elementHandle();
    await page
      .getByRole("link", { name: "Start practising", exact: true })
      .click();
    await expect
      .poll(() => handle!.evaluate((el: HTMLVideoElement) => el.paused))
      .toBe(true);
  });
}
