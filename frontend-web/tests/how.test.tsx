import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, expect, it, vi } from "vitest";
import How from "../src/How";
import ServiceNotice from "../src/ServiceNotice";

afterEach(() => vi.useRealTimers());

it("shows the load notice only when the available route is local Gemma", () => {
  const { rerender } = render(<ServiceNotice />);
  expect(screen.queryByRole("status")).toBeNull();
  for (const model of [
    "google:gemini-2.5-flash",
    "groq:llama",
    "ollama:gemma3:4b",
    null,
  ]) {
    rerender(
      <ServiceNotice
        health={{ status: "ok", ai_service: { available: true, model } }}
      />,
    );
    expect(screen.queryByRole("status")).toBeNull();
  }
  rerender(
    <ServiceNotice
      health={{
        status: "ok",
        ai_service: {
          available: true,
          model: "ollama:gemma3:4b",
          reason: "local_fallback",
        },
      }}
    />,
  );
  expect(screen.getByRole("status")).toHaveTextContent("may take longer");
  rerender(
    <ServiceNotice
      health={{
        status: "ok",
        ai_service: {
          available: false,
          model: "ollama:gemma3:4b",
          reason: "local_fallback",
        },
      }}
    />,
  );
  expect(screen.queryByRole("status")).toBeNull();
});

it("shows the real site video, its accessible description and the three requested steps", () => {
  const { container } = render(
    <MemoryRouter>
      <How />
    </MemoryRouter>,
  );
  const video = container.querySelector("video")!;
  expect(video).toHaveAttribute("controls");
  expect(video).toHaveAttribute("playsinline");
  expect(video).toHaveAttribute("preload", "metadata");
  expect(video).not.toHaveAttribute("autoplay");
  expect(video).not.toHaveAttribute("muted");
  expect(video.querySelector("source")).toHaveAttribute(
    "src",
    "/static/how-it-works.mp4",
  );
  expect(screen.getByText(/screen recording of the site/)).toBeVisible();
  for (const name of [
    "Make it yours",
    "Practise with purpose",
    "Try a better approach",
  ]) {
    expect(screen.getByRole("heading", { name })).toBeVisible();
  }
  expect(
    screen.getByRole("link", { name: "Start practising" }),
  ).toHaveAttribute("href", "/new");
});

it("provides a text account of the complete recorded flow", () => {
  render(
    <MemoryRouter>
      <How />
    </MemoryRouter>,
  );
  fireEvent.click(screen.getByText("What you’ll see in the video"));
  expect(screen.getByText(/three featured examples/)).toBeVisible();
  expect(screen.getByText(/all your negotiations live here/)).toBeVisible();
  expect(screen.getByText(/Exchange three messages/)).toBeVisible();
  expect(
    screen.getByText(/Accept the offer beside the reply box/),
  ).toBeVisible();
});
