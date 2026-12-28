import type { ScenarioInput, ItemInput } from "./types";
export type Entry = { role: string; text: string; ref?: string | null };
export type SetupState = {
  step: string;
  item: number;
  answers: ScenarioInput;
  log: Entry[];
  history: Omit<SetupState, "history">[];
  example_arguments?: { text: string; priority: string }[];
  example_context?: string;
};
export const fresh = (): SetupState => ({
  step: "title",
  item: 0,
  answers: {
    title: "",
    kind: "JOB_TERMS",
    kind_label: "",
    counterpart: "",
    context: "",
    difficulty: "MEDIUM",
    meeting_at: null,
    counterpart_role: "",
    counterpart_traits: [],
    items: [{} as ItemInput],
  },
  log: [],
  history: [],
});
export const questions: Record<string, string> = {
  title:
    "Let's set this up together. What are you negotiating? Give it a short name, like 'Raise talk' or 'Tutoring price'.",
  counterpart:
    "Who are you negotiating with? Give their name, and what their role is — for example, your manager Tom, or Dana the seller.",
  kind: "What kind of negotiation is it?",
  kind_label: "What would you call it?",
  item_name:
    "What exactly are you trying to agree on? For example a price, a salary, an hourly rate, days off.",
  unit: "What kind of number is it?",
  unit_label: "What do you measure it in?",
  direction: "Is a higher number better for you?",
  start: "What is it now?",
  target: "And the number you're aiming for?",
  floor:
    "What's the least you'd accept? Beyond it, you'd rather walk away. Your floor stays private.",
  more: "Anything else on the table?",
  date: "When is the real conversation?",
};
export function parseNumber(text: string) {
  const clean = text
    .trim()
    .replace(/\s+(or more|or less)$/i, "")
    .replaceAll(",", "");
  if (!/^\d+(\.\d+)?k?$/i.test(clean))
    throw new Error(
      `'${text}' isn't a number. Type the amount as digits, like 18,000 or 18k.`,
    );
  const value =
    Number(clean.replace(/k$/i, "")) * (/k$/i.test(clean) ? 1000 : 1);
  if (!Number.isFinite(value)) throw new Error("Type a finite number.");
  return value;
}
export function remember(s: SetupState): SetupState {
  const { history, ...snapshot } = structuredClone(s);
  return { ...s, history: [...history, snapshot] };
}
export function fitDraft(s: SetupState) {
  const copy = structuredClone(s);
  while (
    new TextEncoder().encode(JSON.stringify(copy)).length > 20480 &&
    copy.history.length
  )
    copy.history.shift();
  if (new TextEncoder().encode(JSON.stringify(copy)).length > 20480)
    throw new Error(
      "This set-up is too long to keep as a draft. It stays here until you leave the page.",
    );
  return copy;
}
export function restore(saved: Partial<SetupState>): SetupState {
  const base = fresh();
  return {
    ...base,
    ...saved,
    step: saved.step === "date" ? "draft" : saved.step || base.step,
    answers: {
      ...base.answers,
      ...saved.answers,
      context: saved.example_context || saved.answers?.context || "",
    },
    history: saved.history || [],
  };
}
// Label suggestions affect spelling only; accepting one always requires a click.
export function closeLabel(
  typed: string,
  candidates: string[],
): string | undefined {
  const a = typed.trim().toLocaleLowerCase();
  let best: string | undefined;
  let bestScore = 0.8;
  for (const candidate of candidates) {
    const b = candidate.toLocaleLowerCase();
    if (a === b) return undefined;
    const row = Array.from({ length: b.length + 1 }, (_, i) => i);
    for (let i = 1; i <= a.length; i++) {
      let diagonal = row[0];
      row[0] = i;
      for (let j = 1; j <= b.length; j++) {
        const old = row[j];
        row[j] = Math.min(
          row[j] + 1,
          row[j - 1] + 1,
          diagonal + (a[i - 1] === b[j - 1] ? 0 : 1),
        );
        diagonal = old;
      }
    }
    const score = 1 - row[b.length] / Math.max(a.length, b.length);
    if (score >= bestScore) {
      best = candidate;
      bestScore = score;
    }
  }
  return best;
}
