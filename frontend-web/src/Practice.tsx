import { useEffect, useState, useRef } from "react";
import {
  Link,
  useNavigate,
  useParams,
  useSearchParams,
} from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import PendingReplyNotice from "./PendingReplyNotice";
import {
  api,
  optional,
  attempts,
  itemBody,
  scenarioBody,
  ApiError,
} from "./api";
import type {
  Scenario,
  ScenarioInput,
  Attempt,
  Round,
  Outcome,
  Feedback,
  Summary,
  Argument,
} from "./types";
import {
  ErrorBox,
  Loading,
  Modal,
  Confirm,
  Track,
  Field,
  date,
  kinds,
  levels,
  number,
  useAI,
  useAction,
} from "./ui";
import { ScenarioFields } from "./Setup";
const verdict = (r: Outcome) =>
  ({
    REACHED_TARGET: "Reached your target",
    MAXED_OUT: "Got all they could give",
    LEFT_ON_TABLE: `Left ${number(r.gap_to_limit, r)} on the table`,
    NO_DEAL: "No deal",
  })[r.verdict] || r.verdict;
function useScenario(id: number) {
  return useQuery({
    queryKey: ["scenario", id],
    queryFn: () => api<Scenario>(`/scenarios/${id}`),
    enabled: !!id,
  });
}
function useAttempts(id: number) {
  return useQuery({
    queryKey: ["attempts", id],
    queryFn: () => attempts(id),
    enabled: !!id,
  });
}
export function Room() {
  const id = Number(useParams().id);
  const q = useScenario(id);
  const tries = useAttempts(id);
  const summary = useQuery({
    queryKey: ["summary", id],
    queryFn: () => api<Summary>(`/scenarios/${id}/summary`),
  });
  const nav = useNavigate();
  const [params, setParams] = useSearchParams();
  const [editing, setEditing] = useState(false);
  const [resume, setResume] = useState(false);
  const a = useAction();
  const ai = useAI();
  if (q.isPending) return <Loading text="Loading the room…" />;
  if (q.error || !q.data) return <ErrorBox error={q.error} />;
  const s = q.data;
  if (params.has("intro"))
    return <Intro scenario={s} close={() => setParams({})} />;
  if (params.get("view") === "tries")
    return (
      <>
        <Link to={`/scenario/${id}`}>← The room</Link>
        <h1>Practice history</h1>
        <TryTree list={tries.data || []} />
      </>
    );
  return (
    <>
      <section className="room-heading">
        <small>The negotiation room</small>
        <div className="row">
          <h1>{s.title}</h1>
          {s.is_example && <span className="pill">Example</span>}
        </div>
        <p>
          Talk with {s.counterpart} · {levels[s.difficulty]}
        </p>
        <div className="row">
          <button onClick={() => setEditing(true)}>Edit</button>
          <Confirm
            title="Delete negotiation"
            onConfirm={async () => {
              await api(`/scenarios/${id}`, "DELETE");
              nav("/negotiations");
            }}
          >
            This deletes “{s.title}” and its arguments. Delete its tries first.
          </Confirm>
        </div>
      </section>
      <div className="room-actions">
        {tries.data?.some((t) => t.status === "ACTIVE") && (
          <button disabled={!ai} onClick={() => setResume(true)}>
            Continue practice
          </button>
        )}
        <button
          className="primary"
          disabled={!ai || !!a.busy}
          onClick={() => setParams({ intro: "1" })}
        >
          Start practice chat
        </button>
        <Link className="button" to={`/scenario/${id}?view=tries`}>
          Practice history
        </Link>
      </div>
      <ErrorBox error={a.error || tries.error || summary.error} />
      <div className="preparation">
        <section className="panel">
          <h2>Your numbers</h2>
          <small>Use Edit to change your numbers or make a copy.</small>
          <details>
            <summary>What is a walk-away point?</summary>It’s the least
            favourable offer you’d still accept. You can keep it private and use
            it to decide when to walk away.
          </details>
          {s.items.map((i) => (
            <div className="terms" key={i.id}>
              <h3>{i.name}</h3>
              <div className="numbers">
                <span>
                  Now<strong>{number(i.start_value, i)}</strong>
                </span>
                <span>
                  Your walk-away point
                  <strong>{number(i.walk_away_value, i)}</strong>
                </span>
                <span>
                  Target<strong>{number(i.target_value, i)}</strong>
                </span>
              </div>
              <Track item={i} />
            </div>
          ))}
        </section>
        <details className="prepare-points">
          <summary>Prepare your talking points</summary>
          <Arguments id={id} compact />
        </details>
      </div>
      <section className="panel">
        <h2>Your tries</h2>
        {tries.isPending ? (
          <Loading />
        ) : tries.data?.length ? (
          <div className="row">
            {tries.data.map((t, n) => (
              <Link className="button" to={`/attempt/${t.id}`} key={t.id}>
                Try {n + 1} ·{" "}
                {t.status === "ACTIVE"
                  ? `in progress, round ${Math.min(t.rounds_used + 1, t.max_rounds)}`
                  : t.status === "DEAL"
                    ? "deal"
                    : "no deal"}
              </Link>
            ))}
          </div>
        ) : (
          <p>No tries yet. Start practising to make your first one.</p>
        )}
      </section>
      {editing && (
        <EditScenario
          scenario={s}
          hasTries={!!tries.data?.length}
          close={() => setEditing(false)}
        />
      )}{" "}
      {params.has("intro") && (
        <Intro scenario={s} close={() => setParams({})} />
      )}{" "}
      {resume && (
        <Modal title="Continue practice" onClose={() => setResume(false)}>
          {tries.data
            ?.filter((t) => t.status === "ACTIVE")
            .map((t) => (
              <article className="panel" key={t.id}>
                <h3>
                  Try {(tries.data || []).findIndex((v) => v.id === t.id) + 1} ·
                  Round {t.rounds_used} of {t.max_rounds}
                </h3>
                <p>
                  {t.rounds.at(-1)?.counterpart_message ||
                    "Your first message opens the conversation."}
                </p>
                {t.rounds.at(-1)?.counterpart_offer.map((o) => (
                  <p key={o.item_id}>
                    {s.items.find((i) => i.id === o.item_id)?.name}:{" "}
                    {number(
                      o.value,
                      s.items.find((i) => i.id === o.item_id),
                    )}
                  </p>
                ))}
                <Link className="button" to={`/attempt/${t.id}`}>
                  Continue
                </Link>
              </article>
            ))}
          {!tries.data?.some((t) => t.status === "ACTIVE") && (
            <p>No active tries. Start practising to make a new one.</p>
          )}
          <button
            onClick={() => {
              setResume(false);
              setParams({ intro: "1" });
            }}
          >
            Start a new try
          </button>
        </Modal>
      )}
    </>
  );
}
function EditScenario({
  scenario: s,
  hasTries,
  close,
}: {
  scenario: Scenario;
  hasTries: boolean;
  close: () => void;
}) {
  const [value, setValue] = useState<ScenarioInput>(scenarioBody(s));
  const a = useAction();
  const nav = useNavigate();
  return (
    <Modal
      title={
        hasTries ? "Start a new negotiation from this one" : "Edit negotiation"
      }
      onClose={close}
    >
      <ErrorBox error={a.error} />
      {hasTries ? (
        <>
          <p>
            Your original negotiation and its tries stay exactly as they are.
            Make an editable copy to change its settings.
          </p>
          <button
            disabled={!!a.busy}
            onClick={() =>
              void a.run("Saving…", async () => {
                const copy = await api<Scenario>(
                  `/scenarios/${s.id}/copy`,
                  "POST",
                  { difficulty: s.difficulty },
                );
                nav(`/scenario/${copy.id}`);
                close();
              })
            }
          >
            {a.busy || "Start a new negotiation from this one"}
          </button>
        </>
      ) : (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            void a.run("Saving…", async () => {
              const body = scenarioBody(value);
              const original = scenarioBody(s);
              const changed = Object.fromEntries(
                Object.entries(body).filter(
                  ([k, v]) =>
                    JSON.stringify(v) !==
                    JSON.stringify(original[k as keyof ScenarioInput]),
                ),
              );
              if (!Object.keys(changed).length)
                throw new Error("Nothing to change yet.");
              await api(`/scenarios/${s.id}`, "PATCH", changed);
              close();
            });
          }}
        >
          <ScenarioFields value={value} onChange={setValue} />
          <button className="primary" disabled={!!a.busy}>
            {a.busy || "Save changes"}
          </button>
        </form>
      )}
    </Modal>
  );
}
function Intro({
  scenario: s,
  close,
}: {
  scenario: Scenario;
  close: () => void;
}) {
  const [level, setLevel] = useState(s.difficulty);
  const a = useAction();
  const nav = useNavigate();
  const ai = useAI();
  return (
    <section className="panel intro-page">
      <div className="intro-copy">
        <small>{s.title}</small>
        <h1>Before you start</h1>
        <p>
          Open with what you want and why. After the first offer, try a new
          reason or offer something in return. A strong argument can earn a
          larger concession. When you're ready to finish, choose Accept this
          offer or Walk away.
        </p>
        <p>
          Like a real conversation, what you say stays said. Want to try another
          way? Branch from any of your messages afterwards.
        </p>
        <div className="field">
          <span>Difficulty</span>
          <div className="choices" role="group" aria-label="Difficulty">
            {Object.entries(levels).map(([v, l]) => (
              <button
                key={v}
                aria-pressed={level === v}
                onClick={() => setLevel(v)}
              >
                {l} · {v === "EASY" ? 3 : v === "MEDIUM" ? 5 : 10} rounds
              </button>
            ))}
          </div>
        </div>
        <ErrorBox error={a.error} />
        <button
          className="primary"
          disabled={!!a.busy || !ai}
          onClick={() =>
            void a.run("Saving…", async () => {
              let sid = s.id;
              if (level !== s.difficulty) {
                const list = await attempts(s.id);
                if (list.length) {
                  sid = (
                    await api<Scenario>(`/scenarios/${s.id}/copy`, "POST", {
                      difficulty: level,
                    })
                  ).id;
                } else
                  await api(`/scenarios/${s.id}`, "PATCH", {
                    difficulty: level,
                  });
              }
              const t = await api<Attempt>(
                `/scenarios/${sid}/attempts`,
                "POST",
              );
              close();
              nav(`/attempt/${t.id}`);
            })
          }
        >
          {a.busy || "Enter practice chat"}
        </button>
        <button className="back" onClick={close}>
          Back to the room
        </button>
      </div>
      <img
        className="intro-art"
        src="/static/illustrations/agora.webp"
        alt=""
      />
    </section>
  );
}
function Arguments({
  id,
  onPick,
  compact = false,
}: {
  id: number;
  compact?: boolean;
  onPick?: (text: string) => void;
}) {
  const q = useQuery({
    queryKey: ["arguments", id],
    queryFn: () => api<Argument[]>(`/scenarios/${id}/arguments`),
  });
  const [edit, setEdit] = useState<Partial<Argument>>();
  const a = useAction();
  return (
    <section className={compact ? "compact-arguments" : "panel"}>
      <div className="row spread">
        {!compact && <h2>Your arguments</h2>}
        <button onClick={() => setEdit({ text: "", priority: "BACKUP" })}>
          New argument
        </button>
      </div>
      {!compact && (
        <small>They show up as quick replies while you practise.</small>
      )}
      <ErrorBox error={q.error || a.error} />
      {q.data?.map((arg) => (
        <article className="argument" key={arg.id}>
          <p>{arg.text}</p>
          <div className="row">
            {onPick && (
              <button onClick={() => onPick(arg.text)}>Use this point</button>
            )}
            <button onClick={() => setEdit(arg)}>Edit</button>
            <Confirm
              title="Delete talking point"
              onConfirm={async () => {
                await api(`/arguments/${arg.id}`, "DELETE");
                await q.refetch();
              }}
            >
              Delete this talking point? Past conversations keep the text you
              sent.
            </Confirm>
          </div>
        </article>
      ))}
      {q.data?.length === 0 && (
        <p>
          No arguments yet. Write the two or three things you most want them to
          hear.
        </p>
      )}
      {edit && (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            void a.run("Saving…", async () => {
              await api(
                edit.id
                  ? `/arguments/${edit.id}`
                  : `/scenarios/${id}/arguments`,
                edit.id ? "PATCH" : "POST",
                { text: edit.text, priority: edit.priority },
              );
              setEdit(undefined);
            });
          }}
        >
          <Field label="Your argument">
            <textarea
              autoFocus
              required
              maxLength={300}
              value={edit.text}
              onChange={(e) => setEdit({ ...edit, text: e.target.value })}
            />
          </Field>
          <button className="primary" disabled={!!a.busy}>
            {a.busy || "Save"}
          </button>
          <button type="button" onClick={() => setEdit(undefined)}>
            Cancel
          </button>
        </form>
      )}
    </section>
  );
}
export function AttemptPage() {
  const id = Number(useParams().id);
  const q = useQuery({
    queryKey: ["attempt", id],
    queryFn: () => api<Attempt>(`/attempts/${id}`),
  });
  const s = useScenario(q.data?.scenario_id || 0);
  const tries = useAttempts(q.data?.scenario_id || 0);
  const [params] = useSearchParams();
  const missing = (error: unknown) =>
    error instanceof ApiError && error.status === 404;
  const readError = q.error || s.error || tries.error;
  const reloading = q.isFetching || s.isFetching || tries.isFetching;
  const reload = (
    <button
      disabled={reloading}
      onClick={() => {
        void q.refetch();
        if (q.data?.scenario_id) {
          void s.refetch();
          void tries.refetch();
        }
      }}
    >
      {reloading ? "Reloading…" : "Reload conversation"}
    </button>
  );
  if (
    (q.error && (!q.data || missing(q.error))) ||
    (s.error && (!s.data || missing(s.error)))
  )
    return (
      <>
        <ErrorBox error={q.error || s.error} />
        {!missing(q.error || s.error) && reload}
        <Link to="/negotiations">Pick another negotiation</Link>
      </>
    );
  if (!q.data || !s.data) return <Loading text="Loading the conversation…" />;
  const t = q.data;
  return (
    <>
      {readError && (
        <div className="notice" role="alert">
          We couldn't refresh this conversation. Your last loaded conversation
          is still shown.
          {reload}
        </div>
      )}
      {t.status === "ACTIVE" || params.has("chat") ? (
        <Conversation
          key={id}
          attempt={t}
          scenario={s.data}
          siblings={tries.data || []}
        />
      ) : (
        <Result
          key={id}
          attempt={t}
          scenario={s.data}
          siblings={tries.data || []}
        />
      )}
    </>
  );
}
const tactics = [
  [
    "Ask for their range",
    "Before we go further, what range do you have in mind?",
  ],
  [
    "Propose a trade",
    "If you can move on this, I can be flexible on something that matters to you.",
  ],
  [
    "Ask what would make it possible",
    "What would need to happen for you to say yes to my number?",
  ],
];
function Conversation({
  attempt: t,
  scenario: s,
  siblings,
}: {
  attempt: Attempt;
  scenario: Scenario;
  siblings: Attempt[];
}) {
  const a = useAction();
  const ai = useAI();
  const qc = useQueryClient();
  const [text, setText] = useState(
    sessionStorage.getItem(`reply-${t.id}`) || "",
  );
  const [uncertain, setUncertain] = useState(false);
  const [sendFailed, setSendFailed] = useState(false);
  const [managePoints, setManagePoints] = useState(false);
  const talking = useQuery({
    queryKey: ["arguments", s.id],
    queryFn: () => api<Argument[]>(`/scenarios/${s.id}/arguments`),
  });
  const [branch, setBranch] = useState<Round>();
  const live = t.status === "ACTIVE";
  const last = t.rounds.at(-1);
  const requested = s.items
    .map((i) => `${i.name} of ${number(i.target_value, i)}`)
    .join(", ");
  const messages = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (messages.current)
      messages.current.scrollTop = messages.current.scrollHeight;
  }, [t.rounds_used]);
  useEffect(() => {
    sessionStorage.setItem(`reply-${t.id}`, text);
  }, [text, t.id]);
  useEffect(() => {
    const mq = window.matchMedia("(max-width:700px)");
    if (!mq.matches) return;
    const root = document.documentElement;
    const update = () => {
      const nav = document.querySelector("header");
      const offers = document.querySelector(".offerpanel");
      root.style.setProperty(
        "--mobile-nav-height",
        `${Math.ceil(nav?.getBoundingClientRect().height || 64)}px`,
      );
      root.style.setProperty(
        "--mobile-table-height",
        `${Math.ceil(offers?.getBoundingClientRect().height || 200)}px`,
      );
      const vv = window.visualViewport;
      root.style.setProperty(
        "--keyboard-inset",
        `${vv ? Math.max(0, window.innerHeight - vv.height - vv.offsetTop) : 0}px`,
      );
    };
    const observer = new ResizeObserver(update);
    for (const selector of ["header", ".offerpanel"]) {
      const el = document.querySelector(selector);
      if (el) observer.observe(el);
    }
    window.visualViewport?.addEventListener("resize", update);
    update();
    return () => {
      observer.disconnect();
      window.visualViewport?.removeEventListener("resize", update);
      for (const name of [
        "--mobile-nav-height",
        "--mobile-table-height",
        "--keyboard-inset",
      ])
        root.style.removeProperty(name);
    };
  }, []);
  const send = (msg: string) =>
    void a.run("Sending…", async () => {
      setText(msg);
      setSendFailed(false);
      const begin = performance.now();
      try {
        const r = await api<Round>(`/attempts/${t.id}/rounds`, "POST", {
          user_message: msg,
        });
        performance.measure("agora-ai-round", {
          start: begin,
          end: performance.now(),
        });
        qc.setQueryData(["attempt", t.id], {
          ...t,
          rounds: [...t.rounds, r],
          rounds_used: t.rounds_used + 1,
        });
        setText("");
        sessionStorage.removeItem(`reply-${t.id}`);
      } catch (e) {
        setSendFailed(true);
        if (e instanceof ApiError && e.uncertain) setUncertain(true);
        throw e;
      }
    });
  return (
    <>
      {!live && (
        <Link className="button primary" to={`/attempt/${t.id}`}>
          See the outcome
        </Link>
      )}
      <div className="workspace">
        <aside className="counterpart">
          <h2
            className={
              s.counterpart.trim().toLowerCase() === "my manager"
                ? "placeholder"
                : ""
            }
          >
            {s.counterpart}
          </h2>
          <p>{s.counterpart_role}</p>
          <small>{s.counterpart_traits.join(" · ")}</small>
          <img src="/static/images/franklin-bust.webp" alt="" />
        </aside>
        <section className="dialogue">
          {" "}
          <div className="row spread conversation-heading">
            <div>
              <Link
                className="back"
                to={`/scenario/${s.id}`}
                aria-label="The room"
              >
                ← The room
              </Link>
              <h1>{s.title}</h1>
              <small>
                Try {siblings.findIndex((v) => v.id === t.id) + 1} · with{" "}
                {s.counterpart} · {levels[s.difficulty]}
              </small>
            </div>
            <span className="pill">
              {live
                ? `Round ${Math.min(t.rounds_used + 1, t.max_rounds)} of ${t.max_rounds}`
                : t.status === "DEAL"
                  ? "Deal"
                  : "No deal"}
            </span>
          </div>
          <div className="messages" ref={messages}>
            {!last && (
              <>
                <p>Send your first message below to start the negotiation.</p>
                <details>
                  <summary>Help with your opening message</summary>
                  <section className="panel">
                    <h3>Not sure how to start?</h3>
                    <p>Say what you want. You can add one short reason.</p>
                    <p>Could we agree on {requested}?</p>
                    <button
                      onClick={() => setText(`Could we agree on ${requested}?`)}
                    >
                      Use this draft
                    </button>
                  </section>
                </details>
              </>
            )}
            {t.rounds.map((r) => (
              <section key={r.id} className="round">
                <small>ROUND {r.number}</small>
                <div className="bubble you">
                  <strong>You</strong>
                  <p>{r.user_message}</p>
                  <button
                    disabled={!ai || !!a.busy}
                    onClick={() => setBranch(r)}
                  >
                    Try a different answer here
                  </button>
                </div>
                <div className="bubble them">
                  <strong>{s.counterpart}</strong>
                  <p>
                    {r.counterpart_message ||
                      "No reply was saved for this round."}
                  </p>
                  <div className="row">
                    {r.counterpart_offer.map((o) => (
                      <span className="pill" key={o.item_id}>
                        {s.items.find((i) => i.id === o.item_id)?.name}{" "}
                        {number(
                          o.value,
                          s.items.find((i) => i.id === o.item_id),
                        )}
                      </span>
                    ))}
                  </div>
                  {r.reply_source === "scripted" && (
                    <small>This is an older scripted reply.</small>
                  )}
                </div>
              </section>
            ))}
          </div>
          <ErrorBox error={a.error} />
          {live && (
            <div className="composer">
              {uncertain && (
                <button
                  onClick={() =>
                    void a.run("Loading…", async () => {
                      await qc.invalidateQueries({
                        queryKey: ["attempt", t.id],
                      });
                      setUncertain(false);
                    })
                  }
                >
                  Reload conversation before sending again
                </button>
              )}
              {t.rounds_used < t.max_rounds ? (
                <>
                  <div className="suggestions">
                    {talking.data?.some(
                      (arg) =>
                        !t.rounds.some(
                          (r) =>
                            r.user_message.trim().toLowerCase() ===
                            arg.text.trim().toLowerCase(),
                        ),
                    ) && (
                      <>
                        <small>Use one of your arguments</small>
                        <div className="quick argument-quick">
                          {talking.data
                            .filter(
                              (arg) =>
                                !t.rounds.some(
                                  (r) =>
                                    r.user_message.trim().toLowerCase() ===
                                    arg.text.trim().toLowerCase(),
                                ),
                            )
                            .map((arg) => (
                              <button
                                key={arg.id}
                                disabled={!ai || !!a.busy}
                                onClick={() => setText(arg.text)}
                              >
                                {arg.text}
                              </button>
                            ))}
                        </div>
                      </>
                    )}
                    <small>
                      {t.rounds_used
                        ? "Use a suggested reply"
                        : "Use a suggested opening"}
                    </small>
                    <div className="quick" aria-label="Quick replies">
                      {[
                        [
                          "Ask for my target",
                          `Could we agree on ${requested}?`,
                        ],
                        ...tactics,
                      ]
                        .filter(
                          ([, msg]) =>
                            !t.rounds.some(
                              (r) =>
                                r.user_message.trim().toLowerCase() ===
                                msg.toLowerCase(),
                            ),
                        )
                        .map(([l, msg]) => (
                          <button
                            disabled={!!a.busy || !ai || uncertain}
                            key={l}
                            onClick={() => setText(msg)}
                          >
                            {l}
                          </button>
                        ))}
                    </div>
                    <button
                      className="manage-points"
                      onClick={() => setManagePoints(true)}
                    >
                      Manage saved arguments ›
                    </button>
                  </div>
                  <form
                    onSubmit={(e) => {
                      e.preventDefault();
                      send(text);
                    }}
                  >
                    <Field
                      label={
                        sendFailed
                          ? "Your unsent message"
                          : `Your reply to ${s.counterpart}…`
                      }
                    >
                      <textarea
                        required
                        maxLength={500}
                        value={text}
                        onChange={(e) => setText(e.target.value)}
                        disabled={!!a.busy}
                        placeholder={`Your reply to ${s.counterpart}…`}
                      />
                    </Field>
                    <div className="row spread">
                      <small>{text.length}/500</small>
                      <button
                        className="primary"
                        disabled={!!a.busy || !ai || uncertain}
                      >
                        {a.busy || (sendFailed ? "Send again" : "Send")}
                      </button>
                    </div>
                    <PendingReplyNotice pending={a.busy === "Sending…"} />
                  </form>
                </>
              ) : (
                <p>
                  That's {t.max_rounds} rounds. Accept the offer or walk away.
                </p>
              )}
              <div
                className="decision-actions"
                role="group"
                aria-label="Finish this try"
              >
                {last && (
                  <>
                    <p className="decision-label">Done talking?</p>
                    <button
                      className="primary"
                      disabled={
                        !!a.busy || uncertain || !last.counterpart_offer.length
                      }
                      onClick={() =>
                        void a.run("Saving…", async () => {
                          const closed = await api<Attempt>(
                            `/attempts/${t.id}/close`,
                            "POST",
                            { outcome: "DEAL" },
                          );
                          qc.setQueryData(["attempt", t.id], closed);
                        })
                      }
                    >
                      Accept this offer
                    </button>
                    <button
                      disabled={!!a.busy || uncertain}
                      onClick={() =>
                        void a.run("Saving…", async () => {
                          const closed = await api<Attempt>(
                            `/attempts/${t.id}/close`,
                            "POST",
                            { outcome: "NO_DEAL" },
                          );
                          qc.setQueryData(["attempt", t.id], closed);
                        })
                      }
                    >
                      Walk away
                    </button>
                  </>
                )}
                {!last && (
                  <small>Send your first message to receive an offer.</small>
                )}
              </div>
            </div>
          )}
        </section>
        <aside className="offerpanel">
          <div className={`offers ${last ? "has-offer" : ""}`}>
            <h2>
              On the table{" "}
              <span className="mobile-round">
                Round {Math.min(t.rounds_used + 1, t.max_rounds)} of{" "}
                {t.max_rounds}
              </span>
            </h2>
            {s.items.map((i) => {
              const o = last?.counterpart_offer.find((o) => o.item_id === i.id);
              return (
                <section className="terms" key={i.id}>
                  <h3>{i.name}</h3>
                  <strong className="big">
                    {number(o?.value ?? i.start_value, i)}
                  </strong>
                  {o && o.value !== i.start_value && (
                    <p className={o.above_floor ? "green" : "rust"}>
                      {o.above_floor ? "Above your floor" : "Below your floor"}
                    </p>
                  )}
                  <div className="offer-goals">
                    <span>Your goal</span>
                    <strong>{number(i.target_value, i)}</strong>
                    <span>Your minimum</span>
                    <strong>{number(i.walk_away_value, i)}</strong>
                  </div>
                  <Track
                    item={i}
                    offers={
                      t.rounds.length
                        ? t.rounds.flatMap((r) =>
                            r.counterpart_offer
                              .filter((o) => o.item_id === i.id)
                              .map((o) => o.value),
                          )
                        : [i.start_value]
                    }
                  />
                </section>
              );
            })}
            <div className="offer-targets">
              <small>
                Your goal · {number(s.items[0].target_value, s.items[0])}
              </small>
              <small>
                Your walk-away point ·{" "}
                {number(s.items[0].walk_away_value, s.items[0])}
              </small>
            </div>
            <details>
              <summary>Show the track</summary>
              {s.items.map((i) => (
                <section key={i.id}>
                  <strong>{i.name}</strong>
                  <Track
                    item={i}
                    offers={t.rounds.flatMap((r) =>
                      r.counterpart_offer
                        .filter((o) => o.item_id === i.id)
                        .map((o) => o.value),
                    )}
                  />
                </section>
              ))}
            </details>
            {live && !last && (
              <small className="mobile-opening">
                Send your opening message to begin.
              </small>
            )}
          </div>
          <img
            className="coach-art"
            src="/static/images/aristotle-bust.webp"
            alt=""
          />
        </aside>
      </div>
      {managePoints && (
        <Modal
          title="Manage saved arguments"
          onClose={() => setManagePoints(false)}
        >
          <Arguments id={s.id} compact onPick={setText} />
        </Modal>
      )}
      {branch && (
        <Fork
          attempt={t}
          round={branch.number}
          close={() => setBranch(undefined)}
        />
      )}
    </>
  );
}
function Fork({
  attempt: t,
  round,
  close,
}: {
  attempt: Attempt;
  round: number;
  close: () => void;
}) {
  const [r, setR] = useState(round);
  const [text, setText] = useState("");
  const [uncertain, setUncertain] = useState(false);
  const a = useAction();
  const nav = useNavigate();
  const ai = useAI();
  return (
    <Modal title="Try a different answer" onClose={close}>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          void a.run("Sending…", async () => {
            try {
              const newTry = await api<Attempt>(
                `/attempts/${t.id}/fork`,
                "POST",
                { from_round: r, user_message: text },
              );
              close();
              nav(`/attempt/${newTry.id}`);
            } catch (e) {
              if (e instanceof ApiError && e.uncertain) setUncertain(true);
              throw e;
            }
          });
        }}
      >
        <Field label="Which round?">
          <select value={r} onChange={(e) => setR(Number(e.target.value))}>
            {t.rounds.map((r) => (
              <option key={r.id} value={r.number}>
                {r.number}
              </option>
            ))}
          </select>
        </Field>
        <Field label={`Your new answer for round ${r}`}>
          <textarea
            required
            maxLength={500}
            value={text}
            onChange={(e) => setText(e.target.value)}
          />
        </Field>
        <ErrorBox error={a.error} />
        {uncertain && (
          <p>
            Close this dialog and reload the room to check for a saved branch
            before trying again.
          </p>
        )}
        <button className="primary" disabled={!!a.busy || !ai || uncertain}>
          {a.busy || "Branch from here"}
        </button>
      </form>
    </Modal>
  );
}
function Result({
  attempt: t,
  scenario: s,
  siblings,
}: {
  attempt: Attempt;
  scenario: Scenario;
  siblings: Attempt[];
}) {
  const q = useQuery({
    queryKey: ["outcome", t.id],
    queryFn: () => api<Outcome[]>(`/attempts/${t.id}/outcome`),
  });
  const [branch, setBranch] = useState(false);
  const nav = useNavigate();
  const [intro, setIntro] = useState(false);
  const a = useAction();
  const parent = useQuery({
    queryKey: ["outcome", t.parent_attempt_id],
    enabled:
      !!t.parent_attempt_id &&
      siblings.some(
        (p) => p.id === t.parent_attempt_id && p.status !== "ACTIVE",
      ),
    queryFn: () => api<Outcome[]>(`/attempts/${t.parent_attempt_id}/outcome`),
  });
  if (q.isPending) return <Loading text="Loading the outcome…" />;
  return (
    <>
      <Link className="back" to={`/attempt/${t.id}?chat=1`}>
        Back to the conversation
      </Link>
      <section className="pagehero">
        <div>
          <small>
            Try {siblings.findIndex((v) => v.id === t.id) + 1} ·{" "}
            {t.status === "DEAL" ? "Deal" : "No deal"} after {t.rounds_used}{" "}
            rounds
          </small>
          <h1>
            {t.status === "DEAL"
              ? `You closed at ${number(q.data?.[0]?.agreed, s.items[0])}.`
              : "No deal this time."}
          </h1>
          <p>
            {t.status === "NO_DEAL"
              ? "You walked away, so nothing was agreed."
              : `${q.data?.filter((i) => i.above_floor).length} of ${q.data?.length} items closed at or past your walk-away point.`}
          </p>
        </div>
        <img src="/static/images/franklin-bust.webp" alt="" />
      </section>
      <ErrorBox error={q.error || parent.error || a.error} />
      <FeedbackCard attempt={t} />
      <section className="panel terms-table">
        <h2>Terms at a glance</h2>
        {q.data?.map((r) => (
          <section className="terms" key={r.item_id}>
            <strong>{r.name}</strong>
            <div className="numbers">
              <span>
                Your target<strong>{number(r.target_value, r)}</strong>
              </span>
              <span>
                Your walk-away point
                <strong>{number(r.walk_away_value, r)}</strong>
              </span>
              <span>
                Agreed
                <strong>
                  {r.agreed === null ? "No agreement" : number(r.agreed, r)}
                </strong>
              </span>
            </div>
            <p>{verdict(r)}</p>
          </section>
        ))}
      </section>
      {t.rounds.some((r) => r.assessment === "assessed") && (
        <p>
          Your arguments moved them in{" "}
          {
            t.rounds.filter(
              (r) => r.assessment === "assessed" && r.argument_moved,
            ).length
          }{" "}
          of {t.rounds.filter((r) => r.assessment === "assessed").length}{" "}
          assessed rounds.
        </p>
      )}
      <div className="row">
        <button className="primary" onClick={() => setIntro(true)}>
          Practise again
        </button>
        {t.rounds_used > 0 && (
          <button onClick={() => setBranch(true)}>
            Try a different answer
          </button>
        )}
      </div>
      <h2>Your tries</h2>
      <TryTree list={siblings} here={t.id} />
      <div className="dangerzone">
        <Confirm
          title="Delete this try"
          onConfirm={async () => {
            await api(`/attempts/${t.id}`, "DELETE");
            sessionStorage.removeItem(`reply-${t.id}`);
            nav(`/scenario/${s.id}`);
          }}
        >
          Delete this try, its conversation and coach feedback? Delete any tries
          branched from it first.
        </Confirm>
      </div>
      {branch && <Fork attempt={t} round={1} close={() => setBranch(false)} />}{" "}
      {intro && <Intro scenario={s} close={() => setIntro(false)} />}
    </>
  );
}
const tacticWords: Record<string, string> = {
  ANCHOR: "Named a number",
  JUSTIFY: "Gave a reason",
  QUESTION: "Asked a question",
  TRADE: "Offered a trade",
  CONCEDE: "Moved toward them",
  ALTERNATIVE: "Mentioned another option",
  ACCEPT: "Accepted",
  OTHER: "Other",
};
function FeedbackCard({ attempt: t }: { attempt: Attempt }) {
  const q = useQuery({
    queryKey: ["feedback", t.id],
    queryFn: () => optional<Feedback>(`/attempts/${t.id}/feedback`),
  });
  const a = useAction();
  const qc = useQueryClient();
  const ai = useAI();
  return (
    <section className="panel">
      <h2>Coach feedback</h2>
      <ErrorBox error={q.error || a.error} />
      {q.isPending && <Loading />}
      {q.data && (
        <>
          <section className="feedback-next">
            <strong>Next time</strong>
            <p>{q.data.next_try}</p>
          </section>
          <strong>What worked</strong>
          <ul>
            {q.data.strengths.map((x, i) => (
              <li key={i}>{x}</li>
            ))}
          </ul>
          {q.data.missed.length > 0 && (
            <>
              <strong>What you could try</strong>
              <ul>
                {q.data.missed.map((x, i) => (
                  <li key={i}>{x}</li>
                ))}
              </ul>
            </>
          )}
          <details open={q.data.rounds.length <= 2}>
            <summary>Review your messages by round</summary>
            {q.data.rounds.map((r) => (
              <section key={r.number}>
                <strong>
                  Round {r.number} · {tacticWords[r.tactic]}
                  {t.rounds.find((x) => x.number === r.number)?.argument_moved
                    ? " · Moved them"
                    : ""}
                </strong>
                <small className="feedback-excerpt">
                  You wrote “
                  {t.rounds
                    .find((x) => x.number === r.number)
                    ?.user_message.slice(0, 200)}
                  ”
                </small>
                <p>{r.note}</p>
              </section>
            ))}
          </details>
        </>
      )}
      {t.rounds_used === 0 ? (
        <p>There are no rounds to review.</p>
      ) : (
        <>
          {!q.data && <p>Get a round-by-round review of this try.</p>}
          <button
            disabled={!!a.busy || !ai}
            onClick={() =>
              void a.run("Writing your feedback…", async () => {
                const start = performance.now();
                const f = await api<Feedback>(
                  `/attempts/${t.id}/feedback`,
                  "POST",
                );
                performance.measure("agora-ai-feedback", {
                  start,
                  end: performance.now(),
                });
                qc.setQueryData(["feedback", t.id], f);
              })
            }
          >
            {a.busy || (q.data ? "Write it again" : "Get feedback")}
          </button>
        </>
      )}
    </section>
  );
}
function TryTree({ list, here }: { list: Attempt[]; here?: number }) {
  const sorted = [...list].sort((a, b) => a.id - b.id);
  const visit = (
    parent: number | null,
    depth: number,
    seen: Set<number>,
  ): { t: Attempt; depth: number }[] =>
    sorted
      .filter((t) => t.parent_attempt_id === parent && !seen.has(t.id))
      .flatMap((t) => {
        seen.add(t.id);
        return [{ t, depth }, ...visit(t.id, depth + 1, seen)];
      });
  const seen = new Set<number>();
  const rows = visit(null, 0, seen);
  for (const t of sorted) if (!seen.has(t.id)) rows.push({ t, depth: 0 });
  return (
    <div className="trytree">
      {rows.map(({ t, depth }) => (
        <article
          key={t.id}
          className="try"
          style={{ marginLeft: `${Math.min(depth, 4) * 12}px` }}
        >
          <div className="row spread">
            <h3>
              Try {sorted.findIndex((x) => x.id === t.id) + 1} ·{" "}
              {t.status === "ACTIVE"
                ? `In progress · round ${t.rounds_used}`
                : t.status === "DEAL"
                  ? "Deal"
                  : "No deal"}{" "}
              · {t.rounds_used} rounds
            </h3>
            {here === t.id && <span className="pill">you're here</span>}
          </div>
          {t.parent_attempt_id && (
            <>
              <small>
                From Try{" "}
                {sorted.findIndex((x) => x.id === t.parent_attempt_id) + 1},
                round {t.forked_at_round}
              </small>
              <p>
                You tried instead:{" "}
                {
                  t.rounds.find((r) => r.number === t.forked_at_round)
                    ?.user_message
                }
              </p>
            </>
          )}
          {t.status !== "ACTIVE" && <TryOutcome id={t.id} />}
          <Link className="button" to={`/attempt/${t.id}`}>
            {t.status === "ACTIVE" ? "Continue" : "Open"}
          </Link>
        </article>
      ))}
    </div>
  );
}
function TryOutcome({ id }: { id: number }) {
  const q = useQuery({
    queryKey: ["outcome", id],
    queryFn: () => api<Outcome[]>(`/attempts/${id}/outcome`),
  });
  return (
    <>
      <ErrorBox error={q.error} />
      {q.data?.map((i) => (
        <p key={i.item_id}>
          {i.name} {number(i.agreed, i)} · {verdict(i)}
        </p>
      ))}
    </>
  );
}
