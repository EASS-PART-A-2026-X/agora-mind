import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { expect, it, vi } from "vitest";
import How from "../src/How";

it("plays music only on request and stops it when paused, navigating or leaving", () => {
  const play = vi.spyOn(HTMLMediaElement.prototype, "play");
  const pause = vi.spyOn(HTMLMediaElement.prototype, "pause");
  const { container, unmount } = render(
    <MemoryRouter>
      <How />
    </MemoryRouter>,
  );
  const track = container.querySelector("audio")!;
  expect(play).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole("button", { name: "Play walkthrough" }));
  expect(play).toHaveBeenCalledOnce();
  expect(track.volume).toBeLessThan(0.5);
  fireEvent.click(screen.getByRole("button", { name: "Mute music" }));
  expect(track.muted).toBe(true);
  expect(screen.getByRole("button", { name: "Enable music" })).toHaveAttribute(
    "aria-pressed",
    "false",
  );
  fireEvent.click(screen.getByRole("button", { name: "Enable music" }));
  expect(track.muted).toBe(false);
  expect(play).toHaveBeenCalledTimes(2);
  pause.mockClear();
  fireEvent.click(screen.getByRole("button", { name: "Pause walkthrough" }));
  expect(pause).toHaveBeenCalled();
  fireEvent.click(screen.getByRole("button", { name: "Play walkthrough" }));
  pause.mockClear();
  fireEvent.click(screen.getByRole("button", { name: "Next" }));
  expect(pause).toHaveBeenCalled();
  fireEvent.click(screen.getByRole("button", { name: "Play walkthrough" }));
  pause.mockClear();
  unmount();
  expect(pause).toHaveBeenCalled();
});

it("allows silent playback and keeps the walkthrough usable after audio fails", async () => {
  const play = vi.spyOn(HTMLMediaElement.prototype, "play");
  render(
    <MemoryRouter>
      <How />
    </MemoryRouter>,
  );
  fireEvent.click(screen.getByRole("button", { name: "Mute music" }));
  fireEvent.click(screen.getByRole("button", { name: "Play walkthrough" }));
  expect(play).not.toHaveBeenCalled();
  play.mockRejectedValueOnce(new DOMException("Blocked", "NotAllowedError"));
  fireEvent.click(screen.getByRole("button", { name: "Enable music" }));
  await waitFor(() =>
    expect(screen.getByRole("status")).toHaveTextContent(
      "Background music couldn’t play",
    ),
  );
  expect(
    screen.getByRole("button", { name: "Pause walkthrough" }),
  ).toBeEnabled();
  fireEvent.click(screen.getByRole("button", { name: "Enable music" }));
  expect(screen.queryByRole("status")).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "Next" }));
  expect(
    screen.getByRole("heading", { name: "Open with a clear request" }),
  ).toBeVisible();
});
