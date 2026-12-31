import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { expect, it } from "vitest";
import How from "../src/How";

it("uses a single video for synchronized picture and music, without a separate audio player", () => {
  const { container } = render(
    <MemoryRouter>
      <How />
    </MemoryRouter>,
  );
  expect(container.querySelectorAll("video")).toHaveLength(1);
  expect(container.querySelector("audio")).toBeNull();
  expect(container.querySelector("video")).not.toHaveAttribute("loop");
});

it("offers a download and keeps the explanation usable if video loading fails", () => {
  const { container } = render(
    <MemoryRouter>
      <How />
    </MemoryRouter>,
  );
  fireEvent.error(container.querySelector("video")!);
  expect(screen.getByRole("status")).toHaveTextContent(
    "The video couldn’t load",
  );
  expect(screen.getByRole("status").querySelector("a")).toHaveAttribute(
    "href",
    "/static/how-it-works.mp4",
  );
  expect(screen.getByRole("heading", { name: "Make it yours" })).toBeVisible();
  expect(screen.getByRole("link", { name: "Start practising" })).toBeVisible();
});

it("also handles an unsupported or missing video source", () => {
  const { container } = render(
    <MemoryRouter>
      <How />
    </MemoryRouter>,
  );
  fireEvent.error(container.querySelector("source")!);
  expect(screen.getByRole("status")).toHaveTextContent(
    "The video couldn’t load",
  );
});
