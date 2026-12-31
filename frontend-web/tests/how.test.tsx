import { act, fireEvent, render, screen } from "@testing-library/react";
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

it("walks through three exchanges, a decision and specific coach feedback", () => {
  render(
    <MemoryRouter>
      <How />
    </MemoryRouter>,
  );
  expect(
    screen.getByRole("heading", { name: "Know what you’re asking for" }),
  ).toBeVisible();
  for (const opening of [
    /I’d like to discuss/,
    /Over the last quarter/,
    /I can also document/,
  ]) {
    fireEvent.click(screen.getByRole("button", { name: "Next" }));
    expect(screen.getByText(opening)).toBeVisible();
    expect(screen.getByText("Alex · Your manager")).toBeVisible();
  }
  fireEvent.click(screen.getByRole("button", { name: "Next" }));
  expect(screen.getByText("Above your floor of 19,500")).toBeVisible();
  fireEvent.click(screen.getByRole("button", { name: "Next" }));
  expect(screen.getByText("Your coach")).toBeVisible();
  expect(screen.getByText("Next try")).toBeVisible();
  expect(screen.getByRole("button", { name: "Next" })).toBeDisabled();
  expect(
    screen.getByRole("link", { name: "Start practising" }),
  ).toHaveAttribute("href", "/new");
});

it("lets the reader pause, navigate and replay without saving any records", () => {
  vi.useFakeTimers();
  render(
    <MemoryRouter>
      <How />
    </MemoryRouter>,
  );
  fireEvent.click(screen.getByRole("button", { name: "Play walkthrough" }));
  act(() => {
    vi.advanceTimersByTime(20000);
  });
  expect(
    screen.getByRole("heading", { name: "Open with a clear request" }),
  ).toBeVisible();
  fireEvent.click(screen.getByRole("button", { name: "Pause walkthrough" }));
  act(() => {
    vi.advanceTimersByTime(40000);
  });
  expect(
    screen.getByRole("heading", { name: "Open with a clear request" }),
  ).toBeVisible();
  fireEvent.click(screen.getByRole("button", { name: /06Coach feedback/ }));
  fireEvent.click(screen.getByRole("button", { name: "Play walkthrough" }));
  expect(
    screen.getByRole("heading", { name: "Know what you’re asking for" }),
  ).toBeVisible();
});
