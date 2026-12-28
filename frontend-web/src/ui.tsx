import {
  useState,
  type ReactNode,
  useEffect,
  useRef,
  useId,
  cloneElement,
  isValidElement,
  type ReactElement,
} from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "./api";
import type { ItemInput, Item, Health, Scenario } from "./types";
export const kinds: Record<string, string> = {
  JOB_TERMS: "Job terms",
  PURCHASE: "Purchase",
  FREELANCE: "Freelance",
  OTHER: "Other…",
};
export const units: Record<string, string> = {
  CURRENCY: "Money",
  DAYS: "Days",
  HOURS: "Hours",
  PERCENT: "Percent",
  COUNT: "Count",
  CUSTOM: "Other…",
};
export const levels: Record<string, string> = {
  EASY: "Easy",
  MEDIUM: "Medium",
  HARD: "Hard",
};
export function number(
  value: number | null | undefined,
  item?: Pick<ItemInput, "unit" | "unit_label">,
): string {
  if (value == null) return "—";
  const v = new Intl.NumberFormat("en-US", { maximumFractionDigits: 2 }).format(
    value,
  );
  const u = item?.unit;
  return u === "PERCENT"
    ? `${v}%`
    : u === "CUSTOM"
      ? `${v} ${item?.unit_label}`
      : ["DAYS", "HOURS"].includes(u || "")
        ? `${v} ${u === "DAYS" ? (value === 1 ? "day" : "days") : value === 1 ? "hour" : "hours"}`
        : v;
}
export const date = (s: string | null) =>
  s
    ? new Date(s).toLocaleString(undefined, {
        dateStyle: "medium",
        timeStyle: "short",
      })
    : "No date yet";
export const localDate = (s: string | null) =>
  s
    ? new Date(new Date(s).getTime() - new Date(s).getTimezoneOffset() * 60000)
        .toISOString()
        .slice(0, 16)
    : "";
export const blankItem = (): ItemInput => ({
  name: "",
  unit: "CURRENCY",
  unit_label: "",
  direction: "MORE",
  start_value: 0,
  target_value: 0,
  walk_away_value: 0,
});
export function ErrorBox({ error }: { error: unknown }) {
  return error ? (
    <div className="error" role="alert">
      {error instanceof Error ? error.message : String(error)}
    </div>
  ) : null;
}
export function Loading({
  text = "Loading your negotiations…",
}: {
  text?: string;
}) {
  return (
    <p role="status" className="loading">
      {text}
    </p>
  );
}
export function Modal({
  title,
  children,
  onClose,
}: {
  title: string;
  children: ReactNode;
  onClose: () => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const d = ref.current;
    d?.showModal();
    return () => d?.close();
  }, []);
  return (
    <dialog
      ref={ref}
      onCancel={(e) => {
        e.preventDefault();
        onClose();
      }}
    >
      <div className="row spread">
        <h2>{title}</h2>
        <button aria-label="Close dialog" onClick={onClose}>
          ×
        </button>
      </div>
      {children}
    </dialog>
  );
}
export function Confirm({
  title,
  onConfirm,
  children,
}: {
  title: string;
  onConfirm: () => Promise<unknown>;
  children: ReactNode;
}) {
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>();
  return (
    <>
      <button className="danger" onClick={() => setOpen(true)}>
        {title}
      </button>
      {open && (
        <Modal title={`${title}?`} onClose={() => !busy && setOpen(false)}>
          <p>{children}</p>
          <ErrorBox error={error} />
          <div className="row">
            <button disabled={busy} onClick={() => setOpen(false)}>
              Cancel
            </button>
            <button
              className="danger"
              disabled={busy}
              onClick={async () => {
                setBusy(true);
                try {
                  await onConfirm();
                  setOpen(false);
                } catch (e) {
                  setError(e);
                } finally {
                  setBusy(false);
                }
              }}
            >
              {busy ? "Deleting…" : "Delete permanently"}
            </button>
          </div>
        </Modal>
      )}
    </>
  );
}
export function useAction() {
  const [busy, setBusy] = useState("");
  const [error, setError] = useState<unknown>();
  const qc = useQueryClient();
  const lock = useRef(false);
  async function run(label: string, fn: () => Promise<unknown>) {
    if (lock.current) return;
    lock.current = true;
    setBusy(label);
    setError(undefined);
    try {
      await fn();
      await qc.invalidateQueries();
    } catch (e) {
      setError(e);
    } finally {
      lock.current = false;
      setBusy("");
    }
  }
  return { busy, error, setError, run };
}
export function useAI() {
  return (
    useQuery({
      queryKey: ["health"],
      queryFn: () => api<Health>("/health"),
      staleTime: 10000,
    }).data?.ai_service.available === true
  );
}
export function Field({
  label,
  children,
}: {
  label: string;
  children: ReactNode;
}) {
  const id = useId();
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      {isValidElement(children)
        ? cloneElement(children as ReactElement<{ id: string }>, { id })
        : children}
    </div>
  );
}
export function ItemEditor({
  item,
  onChange,
  index = 1,
}: {
  item: ItemInput;
  onChange: (i: ItemInput) => void;
  index?: number;
}) {
  return (
    <fieldset>
      <legend>Item {index}</legend>
      <div className="formgrid">
        <Field label="Item">
          <input
            required
            maxLength={60}
            value={item.name}
            onChange={(e) => onChange({ ...item, name: e.target.value })}
          />
        </Field>
        <Field label="Unit">
          <select
            value={item.unit}
            onChange={(e) => onChange({ ...item, unit: e.target.value })}
          >
            {Object.entries(units).map(([v, l]) => (
              <option key={v} value={v}>
                {l}
              </option>
            ))}
          </select>
        </Field>
        {item.unit === "CUSTOM" && (
          <Field label="Unit name">
            <input
              required
              maxLength={20}
              value={item.unit_label}
              onChange={(e) =>
                onChange({ ...item, unit_label: e.target.value })
              }
            />
          </Field>
        )}
        <Field label="More or less">
          <select
            value={item.direction}
            onChange={(e) => onChange({ ...item, direction: e.target.value })}
          >
            <option value="MORE">More</option>
            <option value="LESS">Less</option>
          </select>
        </Field>
        {(["start_value", "walk_away_value", "target_value"] as const).map(
          (key, n) => (
            <Field key={key} label={["Now", "Your floor", "Your target"][n]}>
              <input
                required
                type="number"
                min={0}
                step="any"
                value={item[key]}
                onChange={(e) =>
                  onChange({ ...item, [key]: e.target.valueAsNumber })
                }
              />
            </Field>
          ),
        )}
      </div>
    </fieldset>
  );
}
export function Track({
  item,
  offers = [],
  limit,
  agreed,
}: {
  item: Item;
  offers?: number[];
  limit?: number;
  agreed?: number | null;
}) {
  const vals = [
    item.start_value,
    item.target_value,
    ...(limit === undefined ? [] : [limit]),
  ];
  const end =
    limit !== undefined &&
    Math.abs(limit - item.start_value) >
      Math.abs(item.target_value - item.start_value)
      ? limit
      : item.target_value;
  const pos = (v: number) =>
    `${Math.max(0, Math.min(100, (100 * (v - item.start_value)) / (end - item.start_value || 1)))}%`;
  const dot = agreed ?? offers.at(-1);
  return (
    <>
      <div
        className="track"
        role="img"
        aria-label={`Now ${number(item.start_value)}, your floor ${number(item.walk_away_value)}, target ${number(item.target_value)}${dot === undefined ? "" : `, on the table ${number(dot)}`}${limit === undefined ? "" : `, their line ${number(limit)}`}`}
      >
        <i className="tick" style={{ left: pos(item.start_value) }} />
        <i className="tick" style={{ left: pos(item.target_value) }} />
        <i className="tick floor" style={{ left: pos(item.walk_away_value) }} />
        {offers.slice(0, -1).map((v, n) => (
          <i className="tick earlier" key={n} style={{ left: pos(v) }} />
        ))}
        {limit !== undefined && (
          <i className="tick line" style={{ left: pos(limit) }} />
        )}
        {dot !== undefined && <i className="dot" style={{ left: pos(dot) }} />}
      </div>
      <small>
        Now {number(item.start_value, item)} · Your floor{" "}
        {number(item.walk_away_value, item)} · Target{" "}
        {number(item.target_value, item)}
        {limit === undefined ? "" : ` · Their line ${number(limit, item)}`}
      </small>
    </>
  );
}

export function exampleWords(s: Scenario): [string, string] {
  const names: Record<string, [string, string]> = {
    "Annual salary review": [
      "Ask for a raise",
      "A salary talk with your manager",
    ],
    "Buying a used car": [
      "Buy for a better price",
      "A car, a flat, a second-hand sofa",
    ],
    "Website redesign quote": ["Quote a client", "Name your price and hold it"],
    "Rent renewal": [
      "Renew your rent",
      "Ask for a lower rent and better terms",
    ],
    "Tutoring hourly rate": [
      "Lower a lesson price",
      "Agree on an hourly rate that works for both sides",
    ],
    "Buying a phone plan": [
      "Get a better phone plan",
      "More data and minutes for less money",
    ],
    "Selling my old laptop": [
      "Sell your laptop",
      "Ask for a fair price for something you own",
    ],
    "Car insurance renewal": [
      "Renew your car insurance",
      "A lower premium and a smaller deductible",
    ],
    "New job offer": [
      "Negotiate a job offer",
      "Better pay, a bonus and remote days",
    ],
    "Gym membership": [
      "Join the gym for less",
      "A lower fee and a few extra perks",
    ],
  };
  return (
    names[s.title] ||
    ([
      ["JOB_TERMS", "Ask for a raise", "A salary talk with your manager"],
      [
        "PURCHASE",
        "Buy for a better price",
        "A car, a flat, a second-hand sofa",
      ],
      ["FREELANCE", "Quote a client", "Name your price and hold it"],
    ]
      .find((x) => x[0] === s.kind)
      ?.slice(1) as [string, string]) || [s.title, ""]
  );
}
