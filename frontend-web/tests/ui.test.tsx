import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { Confirm, Track, number, Field } from "../src/ui";
it("keeps the confirmation open on a server rejection", async () => {
  render(
    <Confirm
      title="Delete this try"
      onConfirm={async () => {
        throw new Error("Delete its forks first.");
      }}
    >
      Deletes feedback too.
    </Confirm>,
  );
  fireEvent.click(screen.getByText("Delete this try"));
  fireEvent.click(screen.getByText("Delete permanently"));
  await waitFor(() =>
    expect(screen.getByRole("alert")).toHaveTextContent(
      "Delete its forks first.",
    ),
  );
  expect(screen.getByText("Cancel")).toBeVisible();
});
it("escapes untrusted text as ordinary React text", () => {
  render(
    <Confirm title="Delete" onConfirm={vi.fn()}>
      {"<img src=x onerror=alert(1)>"}
    </Confirm>,
  );
  fireEvent.click(screen.getByText("Delete"));
  expect(document.querySelector("img")).toBeNull();
  expect(screen.getByText("<img src=x onerror=alert(1)>")).toBeInTheDocument();
});
it("draws the saved values without computing above_floor or verdicts", () => {
  render(
    <Track
      item={{
        id: 1,
        position: 1,
        name: "Money",
        unit: "COUNT",
        unit_label: "",
        direction: "MORE",
        start_value: 10,
        walk_away_value: 15,
        target_value: 20,
      }}
      offers={[10, 12]}
    />,
  );
  expect(screen.getByRole("img")).toHaveAccessibleName(
    "Now 10, your floor 15, target 20, on the table 12",
  );
});
it("formats custom units and fractions", () => {
  expect(number(2.5, { unit: "CUSTOM", unit_label: "sessions" })).toBe(
    "2.5 sessions",
  );
  expect(number(1, { unit: "DAYS", unit_label: "" })).toBe("1 day");
  expect(number(7.5, { unit: "PERCENT", unit_label: "" })).toBe("7.5%");
});

it("selects have a precise accessible label without option text", () => {
  render(
    <Field label="Priority">
      <select defaultValue="BACKUP">
        <option value="LEAD">Main point</option>
        <option value="BACKUP">Backup point</option>
      </select>
    </Field>,
  );
  expect(screen.getByRole("combobox", { name: "Priority" })).toBeVisible();
});
