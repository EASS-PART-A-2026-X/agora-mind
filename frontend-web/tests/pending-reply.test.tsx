import { act, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import PendingReplyNotice from "../src/PendingReplyNotice";

afterEach(() => vi.useRealTimers());

it("explains a slow send, then clears and resets for the next request", () => {
  vi.useFakeTimers();
  const { rerender, unmount } = render(<PendingReplyNotice pending />);
  act(() => {
    vi.advanceTimersByTime(7000);
  });
  expect(screen.queryByRole("status")).toBeNull();
  act(() => {
    vi.advanceTimersByTime(1000);
  });
  expect(screen.getByRole("status")).toHaveTextContent("still being processed");
  expect(screen.getByText("(8 seconds)")).toBeVisible();
  rerender(<PendingReplyNotice pending={false} />);
  expect(screen.queryByRole("status")).toBeNull();
  expect(vi.getTimerCount()).toBe(0);
  rerender(<PendingReplyNotice pending />);
  act(() => {
    vi.advanceTimersByTime(7000);
  });
  expect(screen.queryByRole("status")).toBeNull();
  unmount();
  expect(vi.getTimerCount()).toBe(0);
});
