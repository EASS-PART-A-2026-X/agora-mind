import { useEffect, useRef, useState } from "react";
import { useBlocker, useNavigate, useSearchParams } from "react-router-dom";
import { useQueryClient } from "@tanstack/react-query";
import { api, optional, itemBody, scenarioBody, ApiError } from "./api";
import type {
  Scenario,
  Argument,
  Labels,
  ItemInput,
  ScenarioInput,
} from "./types";
import {
  ErrorBox,
  exampleWords,
  Field,
  ItemEditor,
  Loading,
  Modal,
  blankItem,
  kinds,
  units,
  localDate,
  useAction,
} from "./ui";
import {
  fresh,
  questions,
  remember,
  fitDraft,
  restore,
  parseNumber,
  closeLabel,
  type SetupState,
} from "./setup-state";
export default function Setup() {
  const [params] = useSearchParams();
  const nav = useNavigate();
  const qc = useQueryClient();
  const [state, setState] = useState<SetupState>();
  const [saved, setSaved] = useState<SetupState>();
  const [labels, setLabels] = useState<Labels>({
    kind_labels: [],
    unit_labels: [],
  });
  const [text, setText] = useState("");
  const [warning, setWarning] = useState<unknown>();
  const [discard, setDiscard] = useState(false);
  const [created, setCreated] = useState<number>();
  const createdRef = useRef(false);
  const action = useAction();
  const saving = useRef(Promise.resolve());
  const draftTimer = useRef<ReturnType<typeof setTimeout> | undefined>(
    undefined,
  );
  const [editAnswer, setEditAnswer] = useState<{
    step: string;
    item: number;
    text: string;
  }>();
  const [uncertain, setUncertain] = useState(false);
  const [suggestion, setSuggestion] = useState<{
    typed: string;
    match: string;
  }>();
  const blocker = useBlocker(() => !!state?.log.length && !createdRef.current);
  useEffect(() => {
    let active = true;
    void (async () => {
      try {
        const [draft, l] = await Promise.all([
          optional<{ state: SetupState }>("/draft"),
          api<Labels>("/labels"),
        ]);
        if (!active) return;
        setLabels(l);
        if (draft?.state?.answers && Array.isArray(draft.state.log)) {
          const restored = restore(draft.state);
          if (restored.step === "date") restored.step = "draft";
          if (params.has("resume")) setState(restored);
          else setSaved(restored);
        } else await start();
      } catch (e) {
        setWarning(e);
        setState(fresh());
      }
    })();
    return () => {
      active = false;
    };
  }, []);
  useEffect(() => {
    const handler = (e: BeforeUnloadEvent) => {
      if (state?.log.length && !createdRef.current) {
        e.preventDefault();
      }
    };
    window.addEventListener("beforeunload", handler);
    return () => window.removeEventListener("beforeunload", handler);
  }, [state]);
  useEffect(() => () => clearTimeout(draftTimer.current), []);
  async function start() {
    const id = params.get("example");
    if (id) {
      const [s, args] = await Promise.all([
        api<Scenario>(`/scenarios/${id}`),
        api<Argument[]>(`/scenarios/${id}/arguments`),
      ]);
      const n = fresh();
      n.answers = scenarioBody(s);
      n.step = "draft";
      n.example_arguments = args.map(({ text, priority }) => ({
        text,
        priority,
      }));
      const { history: _history, ...snapshot } = fresh();
      n.history = [snapshot];
      n.log = [
        { role: "you", text: exampleWords(s)[0] },
        {
          role: "coach",
          text: "Here's the example, ready to review. Change anything that isn't right, add what you need, then create it.",
        },
        {
          role: "coach",
          text: "Here's what you'll walk in with. Change anything in place, then create it.",
        },
      ];
      await update(n);
    } else setState(fresh());
  }
  async function update(n: SetupState) {
    clearTimeout(draftTimer.current);
    setState(n);
    return persist(n);
  }
  function changeReview(answers: ScenarioInput) {
    if (!state) return;
    const n = { ...remember(state), answers };
    setState(n);
    clearTimeout(draftTimer.current);
    draftTimer.current = setTimeout(() => void persist(n), 500);
  }
  async function persist(n: SetupState) {
    setWarning(undefined);
    const snapshot = structuredClone(n);
    let success = true;
    saving.current = saving.current.then(async () => {
      try {
        if (snapshot.log.length)
          await api("/draft", "PUT", { state: fitDraft(snapshot) });
        else await removeDraft();
        qc.setQueryData(
          ["draft"],
          snapshot.log.length ? { state: snapshot } : null,
        );
      } catch (e) {
        setWarning(e);
        success = false;
      }
    });
    await saving.current;
    return success;
  }
  async function removeDraft() {
    try {
      await api("/draft", "DELETE");
    } catch (e) {
      if (!(e instanceof ApiError && e.status === 404)) throw e;
    }
  }
  async function answer(value: string, confirmed = false) {
    if (!state) return;
    let n = remember(state);
    n = structuredClone(n);
    const step = n.step;
    const i = n.answers.items[n.item];
    if (!confirmed && (step === "kind_label" || step === "unit_label")) {
      const match = closeLabel(
        value,
        step === "kind_label"
          ? [
              ...Object.values(kinds).filter((v) => v !== "Other…"),
              ...labels.kind_labels,
            ]
          : [
              ...Object.values(units).filter((v) => v !== "Other…"),
              ...labels.unit_labels,
            ],
      );
      if (match) {
        setSuggestion({ typed: value, match });
        return;
      }
    }
    const itemFields: Record<string, keyof ItemInput> = {
      item_name: "name",
      unit: "unit",
      unit_label: "unit_label",
      direction: "direction",
      start: "start_value",
      target: "target_value",
      floor: "walk_away_value",
    };
    if (step === "title") {
      if (
        value.length > 40 &&
        !window.confirm("That's a bit long for a name. Keep it?")
      )
        return;
      n.answers.title = value;
      n.step = "counterpart";
    } else if (step === "counterpart") {
      n.answers.counterpart = value;
      n.step = "kind";
    } else if (step === "kind") {
      n.answers.kind = value;
      n.step = value === "OTHER" ? "kind_label" : "item_name";
    } else if (step === "kind_label") {
      const built = Object.entries(kinds).find(
        ([, label]) => label.toLowerCase() === value.toLowerCase(),
      );
      if (built) {
        n.answers.kind = built[0];
        n.answers.kind_label = "";
      } else {
        await api("/labels", "POST", { kind: "kind", text: value });
        n.answers.kind_label = value;
      }
      n.step = "item_name";
    } else if (step === "more") {
      if (value === "Add another") {
        n.answers.items.push({} as ItemInput);
        n.item++;
        n.step = "item_name";
      } else n.step = "draft";
    } else if (step === "date") {
      n.answers.meeting_at =
        value === "No date yet" ? null : new Date(value).toISOString();
      n.step = "draft";
    } else {
      let v: string | number = value;
      if (["start", "target", "floor"].includes(step)) v = parseNumber(value);
      Object.assign(i, { [itemFields[step]]: v });
      if (step === "unit" && value !== "CUSTOM") i.unit_label = "";
      if (step === "unit_label") {
        const built = Object.entries(units).find(
          ([, label]) => label.toLowerCase() === value.toLowerCase(),
        );
        if (built) {
          i.unit = built[0];
          i.unit_label = "";
        } else await api("/labels", "POST", { kind: "unit", text: value });
      }
      if (step === "target" || step === "floor")
        await api(
          "/items/check",
          "POST",
          itemBody({
            ...i,
            walk_away_value:
              step === "target" ? i.start_value : i.walk_away_value,
          }),
        );
      const next: Record<string, string> = {
        item_name: "unit",
        unit: value === "CUSTOM" ? "unit_label" : "direction",
        unit_label: "direction",
        direction: "start",
        start: "target",
        target: "floor",
        floor: n.answers.items.length >= 3 ? "draft" : "more",
      };
      n.step = next[step];
    }
    n.log.push(
      { role: "coach", text: questions[step] || step },
      {
        role: "you",
        text: kinds[value] || units[value] || value,
        ref: step + (itemFields[step] ? ":" + n.item : ""),
      },
    );
    await update(n);
    setText("");
  }
  async function saveAnswer() {
    if (!state || !editAnswer) return;
    const n = structuredClone(remember(state));
    const { step, item, text: value } = editAnswer;
    const fields: Record<string, string> = {
      item_name: "name",
      unit: "unit",
      unit_label: "unit_label",
      direction: "direction",
      start: "start_value",
      target: "target_value",
      floor: "walk_away_value",
    };
    if (fields[step]) {
      const i = n.answers.items[item];
      Object.assign(i, {
        [fields[step]]: ["start", "target", "floor"].includes(step)
          ? parseNumber(value)
          : value,
      });
      if (i.start_value !== undefined && i.target_value !== undefined)
        await api(
          "/items/check",
          "POST",
          itemBody({
            ...i,
            walk_away_value: i.walk_away_value ?? i.start_value,
          }),
        );
    } else if (step === "date")
      n.answers.meeting_at = value ? new Date(value).toISOString() : null;
    else Object.assign(n.answers, { [step]: value });
    const ref = step + (fields[step] ? ":" + item : "");
    n.log = n.log.map((e) => (e.ref === ref ? { ...e, text: value } : e));
    await update(n);
    setEditAnswer(undefined);
  }
  async function create() {
    if (!state) return;
    await action.run("Saving…", async () => {
      let id = created;
      try {
        clearTimeout(draftTimer.current);
        await saving.current;
        if (!id) {
          const s = await api<Scenario>(
            "/scenarios",
            "POST",
            scenarioBody(state.answers),
          );
          id = s.id;
          setCreated(id);
        }
        for (const arg of state.example_arguments || []) {
          try {
            await api(`/scenarios/${id}/arguments`, "POST", arg);
          } catch {
            setWarning(
              "Created the negotiation, but some example arguments could not be copied. Add them in the room.",
            );
            break;
          }
        }
        try {
          await removeDraft();
        } catch {
          window.alert(
            "Your negotiation was created. The old setup draft could not be removed; you can discard it later.",
          );
        }
        createdRef.current = true;
        await qc.invalidateQueries();
        nav(`/scenario/${id}?intro=1`);
      } catch (e) {
        if (e instanceof ApiError && e.uncertain) setUncertain(true);
        throw e;
      }
    });
  }
  async function undo() {
    if (!state?.history.length) return;
    const n = structuredClone(state);
    const prev = n.history.pop()!;
    await update(restore({ ...prev, history: n.history }));
  }
  const runAnswer = (value: string) =>
    void action.run("Checking…", () => answer(value));
  return (
    <>
      <section className="pagehero setup-heading">
        <img src="/static/images/aristotle-bust.webp" alt="" />
        <div className="overline">Preparation</div>
        <h1>New negotiation</h1>
        <p>A few questions, then you practise.</p>
        <button onClick={() => setDiscard(true)}>Discard</button>
      </section>
      <ErrorBox error={action.error} />
      {warning && (
        <div className="notice" role="alert">
          <ErrorBox error={warning} />
          <p>
            Your answers stay here. Check your connection and save the draft
            again before leaving.
          </p>
          {state && (
            <button onClick={() => void update(state)}>Save draft again</button>
          )}
        </div>
      )}
      {!state && !saved && <Loading />}
      {saved && !state && (
        <section className="panel">
          <h2>Continue your draft or start over?</h2>
          <p>{saved.answers.title}</p>
          <div className="row">
            <button
              onClick={() => {
                setState(saved);
                setSaved(undefined);
              }}
            >
              Continue
            </button>
            <button onClick={() => setDiscard(true)}>Start over</button>
          </div>
        </section>
      )}
      {state && (
        <>
          <section className="setup-log">
            {state.log.map((e, n) => (
              <div
                className={`bubble ${e.role === "you" ? "you" : "coach"}`}
                key={n}
              >
                {e.role === "coach" && (
                  <img
                    className="avatar"
                    src="/static/avatars/coach.png"
                    alt="Coach"
                  />
                )}
                <p>{e.text}</p>
                {e.role === "you" &&
                  n === state.log.findLastIndex((x) => x.role === "you") &&
                  state.history.length > 0 && (
                    <button
                      className="undo"
                      disabled={!!action.busy}
                      onClick={() => void action.run("Saving…", undo)}
                    >
                      Undo
                    </button>
                  )}
                {e.role === "you" && e.ref && e.ref !== "more" && (
                  <button
                    aria-label={"Change this answer: " + e.text}
                    disabled={!!action.busy}
                    onClick={() => {
                      const [step, item] = e.ref!.split(":");
                      setEditAnswer({
                        step,
                        item: Number(item || 0),
                        text: e.text,
                      });
                    }}
                  >
                    Change
                  </button>
                )}
              </div>
            ))}
          </section>
          {state.step === "draft" ? (
            <section className="panel draft-card">
              <div className="overline">Your goal</div>
              <ReviewFields
                value={state.answers}
                onChange={changeReview}
                onRemove={(n) =>
                  void update({
                    ...remember(state),
                    answers: {
                      ...state.answers,
                      items: state.answers.items.filter((_, i) => i !== n),
                    },
                  })
                }
                onCheck={(i) =>
                  void action.run("Checking…", () =>
                    api("/items/check", "POST", itemBody(i)),
                  )
                }
              />
              <div className="draft-actions">
                <button
                  className="primary"
                  disabled={!!action.busy || uncertain}
                  onClick={() => void create()}
                >
                  {action.busy || "Create and start practising"}
                </button>
              </div>
              {uncertain && (
                <p role="alert">
                  Reload and check My negotiations before creating again.
                </p>
              )}
              {created && (
                <p>
                  Negotiation #{created} was created.{" "}
                  <button
                    onClick={() => {
                      createdRef.current = true;
                      nav(`/scenario/${created}`);
                    }}
                  >
                    Open the room
                  </button>
                </p>
              )}
            </section>
          ) : (
            <section className="setup-question">
              <div className="bubble coach">
                <img
                  className="avatar"
                  src="/static/avatars/coach.png"
                  alt="Coach"
                />
                <p>{questions[state.step]}</p>
              </div>
              {state.step === "item_name" && (
                <div className="choices">
                  {(
                    {
                      JOB_TERMS: ["Salary", "Days off", "Remote days", "Bonus"],
                      PURCHASE: ["Price", "Delivery days"],
                      FREELANCE: [
                        "Hourly rate",
                        "Project price",
                        "Deadline days",
                      ],
                    }[state.answers.kind] || []
                  )
                    .filter(
                      (v) =>
                        !state.answers.items.some(
                          (i) => i.name?.toLowerCase() === v.toLowerCase(),
                        ),
                    )
                    .map((v) => (
                      <button
                        key={v}
                        disabled={!!action.busy}
                        onClick={() => runAnswer(v)}
                      >
                        {v}
                      </button>
                    ))}
                </div>
              )}
              {state.step === "kind" ||
              state.step === "unit" ||
              state.step === "direction" ||
              state.step === "more" ? (
                <div className="choices">
                  {(state.step === "kind"
                    ? Object.entries(kinds)
                    : state.step === "unit"
                      ? Object.entries(units)
                      : state.step === "direction"
                        ? [
                            ["MORE", "Higher is better (like a salary)"],
                            ["LESS", "Lower is better (like a price you pay)"],
                          ]
                        : [
                            ["Add another", "Add another"],
                            ["That's it", "That's it"],
                          ]
                  ).map(([v, l]) => (
                    <button
                      disabled={!!action.busy}
                      key={v}
                      onClick={() => runAnswer(v)}
                    >
                      {l}
                    </button>
                  ))}
                  {(state.step === "kind"
                    ? labels.kind_labels
                    : state.step === "unit"
                      ? labels.unit_labels
                      : []
                  ).map((l) => (
                    <button
                      disabled={!!action.busy}
                      key={l}
                      onClick={() =>
                        void action.run("Checking…", async () => {
                          const n = remember(state);
                          if (state.step === "kind") {
                            n.answers = {
                              ...n.answers,
                              kind: "OTHER",
                              kind_label: l,
                            };
                            n.step = "item_name";
                          } else {
                            n.answers = structuredClone(n.answers);
                            n.answers.items[n.item] = {
                              ...n.answers.items[n.item],
                              unit: "CUSTOM",
                              unit_label: l,
                            };
                            n.step = "direction";
                          }
                          n.log = [...n.log, { role: "you", text: l }];
                          await update(n);
                        })
                      }
                    >
                      {l}
                    </button>
                  ))}
                </div>
              ) : (
                <form
                  onSubmit={(e) => {
                    e.preventDefault();
                    runAnswer(text);
                  }}
                >
                  <Field
                    label={
                      state.step === "date"
                        ? "Date and time"
                        : "Type your answer…"
                    }
                  >
                    <input
                      autoFocus
                      key={state.step + state.item}
                      disabled={!!action.busy}
                      required
                      type={state.step === "date" ? "datetime-local" : "text"}
                      value={text}
                      onChange={(e) => setText(e.target.value)}
                      maxLength={
                        state.step === "title"
                          ? 120
                          : state.step === "counterpart"
                            ? 80
                            : state.step === "item_name"
                              ? 60
                              : 100
                      }
                    />
                  </Field>
                  <button className="primary" disabled={!!action.busy}>
                    {action.busy ||
                      (state.step === "date" ? "Use this date" : "Send answer")}
                  </button>
                  {state.step === "date" && (
                    <button
                      type="button"
                      disabled={!!action.busy}
                      onClick={() => runAnswer("No date yet")}
                    >
                      No date yet
                    </button>
                  )}
                </form>
              )}
            </section>
          )}
        </>
      )}
      {suggestion && (
        <Modal
          title={`Did you mean ${suggestion.match}?`}
          onClose={() => setSuggestion(undefined)}
        >
          <button
            disabled={!!action.busy}
            onClick={() =>
              void action.run("Checking…", async () => {
                await answer(suggestion.match, true);
                setSuggestion(undefined);
              })
            }
          >
            Yes, {suggestion.match}
          </button>
          <button
            disabled={!!action.busy}
            onClick={() =>
              void action.run("Checking…", async () => {
                await answer(suggestion.typed, true);
                setSuggestion(undefined);
              })
            }
          >
            No, keep {suggestion.typed}
          </button>
        </Modal>
      )}
      {editAnswer && (
        <Modal
          title="Change this answer"
          onClose={() => setEditAnswer(undefined)}
        >
          <ErrorBox error={action.error} />
          <form
            onSubmit={(e) => {
              e.preventDefault();
              void action.run("Checking…", saveAnswer);
            }}
          >
            <Field label="Change this answer">
              {["kind", "unit", "direction"].includes(editAnswer.step) ? (
                <select
                  value={editAnswer.text}
                  onChange={(e) =>
                    setEditAnswer({ ...editAnswer, text: e.target.value })
                  }
                >
                  {Object.entries(
                    editAnswer.step === "kind"
                      ? kinds
                      : editAnswer.step === "unit"
                        ? units
                        : { MORE: "Higher is better", LESS: "Lower is better" },
                  ).map(([v, l]) => (
                    <option value={v} key={v}>
                      {l}
                    </option>
                  ))}
                </select>
              ) : (
                <input
                  value={editAnswer.text}
                  onChange={(e) =>
                    setEditAnswer({ ...editAnswer, text: e.target.value })
                  }
                />
              )}
            </Field>
            <button disabled={!!action.busy}>Save</button>
          </form>
        </Modal>
      )}
      {discard && (
        <Modal title="Discard this set-up?" onClose={() => setDiscard(false)}>
          <p>Your answers will be lost. This cannot be undone.</p>
          <ErrorBox error={action.error} />
          <button onClick={() => setDiscard(false)}>Keep going</button>
          <button
            disabled={!!action.busy}
            onClick={() =>
              void action.run("Deleting…", async () => {
                clearTimeout(draftTimer.current);
                await saving.current;
                await removeDraft();
                createdRef.current = true;
                setDiscard(false);
                setSaved(undefined);
                setState(undefined);
                await qc.invalidateQueries({ queryKey: ["draft"] });
                nav("/");
              })
            }
          >
            Discard
          </button>
        </Modal>
      )}
      {blocker.state === "blocked" && (
        <Modal title="Leave without saving?" onClose={() => blocker.reset()}>
          <p>
            Are you sure you want to leave? Everything you created will be
            deleted.
          </p>
          <button onClick={() => blocker.reset()}>No, keep working</button>
          <button
            disabled={!!action.busy}
            onClick={() =>
              void action.run("Saving…", async () => {
                clearTimeout(draftTimer.current);
                await saving.current;
                await removeDraft();
                qc.setQueryData(["draft"], null);
                blocker.proceed();
              })
            }
          >
            Yes, leave
          </button>
        </Modal>
      )}
    </>
  );
}
export function ScenarioFields({
  value: s,
  onChange,
  setDifficulty = true,
}: {
  value: ScenarioInput;
  onChange: (s: ScenarioInput) => void;
  setDifficulty?: boolean;
}) {
  const patch = (p: Partial<ScenarioInput>) => onChange({ ...s, ...p });
  return (
    <>
      <div className="formgrid">
        <Field label="Title">
          <input
            required
            value={s.title}
            maxLength={120}
            onChange={(e) => patch({ title: e.target.value })}
          />
        </Field>
        <Field label="Who are you negotiating with?">
          <input
            required
            maxLength={80}
            value={s.counterpart}
            onChange={(e) => patch({ counterpart: e.target.value })}
          />
        </Field>
        <Field label="Kind">
          <select
            value={s.kind}
            onChange={(e) => patch({ kind: e.target.value })}
          >
            {Object.entries(kinds).map(([v, l]) => (
              <option key={v} value={v}>
                {l}
              </option>
            ))}
          </select>
        </Field>
        {s.kind === "OTHER" && (
          <Field label="Name for Other">
            <input
              required
              maxLength={30}
              value={s.kind_label}
              onChange={(e) => patch({ kind_label: e.target.value })}
            />
          </Field>
        )}
        {setDifficulty && (
          <Field label="Difficulty">
            <select
              value={s.difficulty}
              onChange={(e) => patch({ difficulty: e.target.value })}
            >
              <option value="EASY">Easy</option>
              <option value="MEDIUM">Medium</option>
              <option value="HARD">Hard</option>
            </select>
          </Field>
        )}
        <Field label="Their role">
          <input
            maxLength={80}
            value={s.counterpart_role}
            onChange={(e) => patch({ counterpart_role: e.target.value })}
          />
        </Field>
        <Field label="Traits (separate with commas)">
          <input
            value={s.counterpart_traits.join(",")}
            onChange={(e) =>
              patch({ counterpart_traits: e.target.value.split(",") })
            }
          />
        </Field>
      </div>
      <Field label="Context">
        <textarea
          maxLength={1000}
          value={s.context}
          onChange={(e) => patch({ context: e.target.value })}
        />
      </Field>
      {s.items.map((item, n) => (
        <div key={n}>
          <ItemEditor
            item={item}
            index={n + 1}
            onChange={(i) =>
              patch({ items: s.items.map((v, j) => (j === n ? i : v)) })
            }
          />
          {s.items.length > 1 && (
            <button
              type="button"
              onClick={() =>
                patch({ items: s.items.filter((_, j) => j !== n) })
              }
            >
              Remove term {n + 1}
            </button>
          )}
        </div>
      ))}
    </>
  );
}
function ReviewFields({
  value: s,
  onChange,
  onRemove,
  onCheck,
}: {
  value: ScenarioInput;
  onChange: (s: ScenarioInput) => void;
  onRemove: (n: number) => void;
  onCheck: (i: ItemInput) => void;
}) {
  const patch = (p: Partial<ScenarioInput>) => onChange({ ...s, ...p });
  return (
    <>
      <div className="formgrid">
        <Field label="Title">
          <input
            maxLength={120}
            value={s.title}
            onChange={(e) => patch({ title: e.target.value })}
          />
        </Field>
        <Field label="Who are you negotiating with?">
          <input
            maxLength={80}
            value={s.counterpart}
            onChange={(e) => patch({ counterpart: e.target.value })}
          />
        </Field>
      </div>
      <Field label="Kind">
        <div className="choices">
          {Object.entries(kinds).map(([v, l]) => (
            <button
              key={v}
              aria-pressed={s.kind === v}
              onClick={() => patch({ kind: v })}
            >
              {l}
            </button>
          ))}
        </div>
      </Field>
      {s.kind === "OTHER" && (
        <Field label="What would you call it?">
          <input
            value={s.kind_label}
            onChange={(e) => patch({ kind_label: e.target.value })}
          />
        </Field>
      )}
      <div className="compact-items">
        <table>
          <thead>
            <tr>
              {["Item", "Unit", "Now", "Walk-away", "Your target"].map((x) => (
                <th key={x}>{x}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {s.items.map((item, n) => (
              <tr key={n}>
                <td>
                  <input
                    aria-label={`Item ${n + 1} name`}
                    value={item.name}
                    onChange={(e) =>
                      patch({
                        items: s.items.map((i, j) =>
                          j === n ? { ...i, name: e.target.value } : i,
                        ),
                      })
                    }
                  />
                </td>
                <td>
                  {item.unit === "CUSTOM" ? item.unit_label : units[item.unit]}
                </td>
                {(
                  ["start_value", "walk_away_value", "target_value"] as const
                ).map((k) => (
                  <td key={k}>
                    <input
                      aria-label={`Item ${n + 1} ${k}`}
                      type="number"
                      min={0}
                      step="any"
                      value={item[k]}
                      onBlur={() => onCheck(item)}
                      onChange={(e) =>
                        patch({
                          items: s.items.map((i, j) =>
                            j === n ? { ...i, [k]: e.target.valueAsNumber } : i,
                          ),
                        })
                      }
                    />
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <details>
        <summary>Remove a term</summary>
        <p>Keep at least one term. Undo restores a removed term.</p>
        {s.items.map((i, n) => (
          <button
            key={n}
            disabled={s.items.length <= 1}
            onClick={() => onRemove(n)}
          >
            Remove {i.name}
          </button>
        ))}
      </details>
    </>
  );
}
