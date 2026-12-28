import { useEffect, useState } from "react";
import { Link, NavLink, Route, Routes, useLocation } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api, optional, scenarios, attempts } from "./api";
import type { Health, Scenario } from "./types";
import { Confirm, exampleWords, ErrorBox, Loading, number } from "./ui";
import Setup from "./Setup";
import { Room, AttemptPage } from "./Practice";
export default function App() {
  const loc = useLocation();
  const qc = useQueryClient();
  const health = useQuery({
    queryKey: ["health"],
    queryFn: () => api<Health>("/health"),
    staleTime: 10000,
  });
  const [online, setOnline] = useState(navigator.onLine);
  const [menuOpen, setMenuOpen] = useState(false);
  useEffect(() => {
    const on = () => setOnline(navigator.onLine);
    window.addEventListener("online", on);
    window.addEventListener("offline", on);
    return () => {
      window.removeEventListener("online", on);
      window.removeEventListener("offline", on);
    };
  }, []);
  useEffect(() => {
    window.scrollTo(0, 0);
    setMenuOpen(false);
  }, [loc.pathname]);
  return (
    <>
      <div className="architecture" aria-hidden="true">
        {["left", "right"].map((side) => (
          <div className={`classical-column column-${side}`} key={side}>
            <div className="column-cap">
              <img src="/static/images/corinthian-column.webp" alt="" />
            </div>
            <div className="column-shaft" />
          </div>
        ))}
      </div>
      <div className="site">
        <header>
          <span className="brand" aria-label="AGORA MIND">
            Agora Mind
          </span>
          <nav className="desktop-nav" aria-label="Main navigation">
            <NavLink
              end
              to="/"
              className={({ isActive }) =>
                isActive ||
                loc.pathname.startsWith("/scenario/") ||
                loc.pathname.startsWith("/attempt/")
                  ? "active"
                  : ""
              }
            >
              Home
            </NavLink>
            <NavLink to="/negotiations">My negotiations</NavLink>
            <NavLink to="/how">How it works</NavLink>
          </nav>
          <div className="mobile-navigation">
            <button
              aria-label="Navigation"
              aria-expanded={menuOpen}
              onClick={() => setMenuOpen(!menuOpen)}
            >
              <span aria-hidden="true" />
            </button>
            {menuOpen && (
              <nav aria-label="Mobile navigation">
                <Link to="/">Home</Link>
                <Link to="/negotiations">My negotiations</Link>
                <Link to="/how">How it works</Link>
              </nav>
            )}
          </div>
        </header>
        <main>
          {!online && (
            <div role="alert" className="error">
              You're offline. Your text stays here. Reconnect, then reload
              before trying a save again.
            </div>
          )}
          {health.error && (
            <>
              <ErrorBox error={health.error} />
              <button onClick={() => void qc.invalidateQueries()}>
                Reload
              </button>
            </>
          )}
          {health.data && !health.data.ai_service.available && (
            <div className="notice" role="status">
              Something went wrong, so live practice is paused for now. Please
              try again later — you can still look at your negotiations, past
              tries and saved feedback.{" "}
              <button onClick={() => void qc.invalidateQueries()}>
                Check again
              </button>
            </div>
          )}
          <Routes>
            <Route path="/" element={<Home />} />
            <Route path="/negotiations" element={<Negotiations />} />
            <Route path="/how" element={<How />} />
            <Route path="/new" element={<Setup />} />
            <Route path="/scenario/:id" element={<Room />} />
            <Route path="/attempt/:id" element={<AttemptPage />} />
            <Route
              path="*"
              element={
                <>
                  <h1>Page not found</h1>
                  <Link to="/">Back home</Link>
                </>
              }
            />
          </Routes>
        </main>
      </div>
    </>
  );
}
function useScenarios() {
  return useQuery({ queryKey: ["scenarios"], queryFn: scenarios });
}
function Home() {
  const q = useScenarios();
  const draft = useQuery({
    queryKey: ["draft"],
    queryFn: () =>
      optional<{ state: { answers?: { title?: string } } }>("/draft"),
  });
  const [showAll, setShowAll] = useState(false);
  const examples = q.data?.filter((s) => s.is_example) || [];
  const featured = ["JOB_TERMS", "PURCHASE", "FREELANCE"]
    .map(
      (k) =>
        examples.filter((s) => s.kind === k).sort((a, b) => a.id - b.id)[0],
    )
    .filter(Boolean);
  const visible = showAll
    ? [...featured, ...examples.filter((s) => !featured.includes(s))]
    : featured;
  return (
    <>
      <section className="hero">
        <div className="hero-copy">
          <h1>
            <span>What would</span> <span>you trade</span>{" "}
            <span>for more?</span>
          </h1>
          <p>
            Rehearse the hard conversation here, before you have it for real.
          </p>
          <div className="hero-actions">
            <Link className="button gold" to="/new">
              Start practising
            </Link>
            <Link className="hero-guide" to="/how">
              See how it works
            </Link>
          </div>
        </div>
        <img
          src="/static/images/athena-black.webp"
          alt="Pallas Athena, Vienna Parliament"
        />
      </section>
      {draft.data && (
        <Link className="button" to="/new?resume=1">
          Continue setup · {draft.data.state.answers?.title || "Your draft"}
        </Link>
      )}
      <h2 className="practice-heading">What do you want to practise?</h2>
      <ErrorBox error={q.error} />
      {q.isPending ? (
        <Loading />
      ) : (
        <div className="cards home-cards">
          {visible.map((s) => {
            const [title, description] = exampleWords(s);
            return (
              <article className="marble" key={s.id}>
                <h3>{title}</h3>
                <p>{description}</p>
                <Link className="practice-link" to={`/new?example=${s.id}`}>
                  Practise this
                </Link>
              </article>
            );
          })}
          {!showAll && examples.length > 3 && (
            <button className="more-examples" onClick={() => setShowAll(true)}>
              Show all examples
            </button>
          )}
          {(showAll || examples.length <= 3) && (
            <article className="marble custom">
              <h3>+</h3>
              <p>Something else</p>
              <Link className="practice-link" to="/new">
                Create your own scenario
              </Link>
            </article>
          )}
        </div>
      )}
    </>
  );
}
function Negotiations() {
  const q = useScenarios();
  const tries = useQuery({ queryKey: ["attempts"], queryFn: () => attempts() });
  const [tab, setTab] = useState("All");
  const groups = (s: Scenario) => {
    const list = tries.data?.filter((a) => a.scenario_id === s.id) || [];
    const active = list.findLast((a) => a.status === "ACTIVE");
    return {
      status: active ? "In progress" : list.length ? "Finished" : "Not started",
      attempt: active || list.at(-1),
    };
  };
  return (
    <>
      <div className="row spread negotiations-heading">
        <h1>My negotiations</h1>
        <Link className="button primary" to="/new">
          New negotiation
        </Link>
      </div>
      <ErrorBox error={q.error || tries.error} />
      {q.isPending || tries.isPending ? (
        <Loading />
      ) : (
        <>
          <div className="tabs" role="group" aria-label="Filter negotiations">
            {["All", "In progress", "Not started", "Finished"].map((t) => (
              <button
                aria-pressed={t === tab}
                key={t}
                onClick={() => setTab(t)}
              >
                {t}{" "}
                {
                  q.data?.filter((s) => t === "All" || groups(s).status === t)
                    .length
                }
              </button>
            ))}
          </div>
          {q.data
            ?.filter((s) => tab === "All" || groups(s).status === tab)
            .map((s) => {
              const { status, attempt: a } = groups(s);
              return (
                <article className="listrow" key={s.id}>
                  <div className="negotiation-title">
                    <strong>{s.title}</strong>
                    {s.is_example && <small className="pill">Example</small>}
                  </div>
                  <div className="negotiation-person">
                    {s.counterpart}
                    {s.counterpart_role ? `, ${s.counterpart_role}` : ""}
                  </div>
                  <div className="negotiation-status">
                    {a
                      ? a.status === "ACTIVE"
                        ? `Round ${Math.min(a.rounds_used + 1, a.max_rounds)} of ${a.max_rounds}`
                        : `Finished: ${a.status === "DEAL" ? "deal" : "no deal"} · ${a.status === "DEAL" ? "Agreed" : "Closed"} on ${a.closed_at ? new Date(a.closed_at).toLocaleDateString(undefined, { day: "numeric", month: "long" }) : ""}`
                      : "Not started"}
                    {a?.status === "ACTIVE" &&
                      a.rounds.at(-1)?.counterpart_offer[0] && (
                        <span>
                          {" "}
                          · Offer{" "}
                          {number(
                            a.rounds.at(-1)!.counterpart_offer[0].value,
                            s.items[0],
                          )}
                          , goal {number(s.items[0].target_value, s.items[0])}
                        </span>
                      )}
                  </div>
                  <Link
                    className={`button ${status === "In progress" ? "primary" : ""}`}
                    to={a ? `/attempt/${a.id}` : `/scenario/${s.id}`}
                  >
                    {status === "In progress"
                      ? "Continue"
                      : status === "Finished"
                        ? "See review"
                        : "Start"}
                  </Link>
                  <details className="row-menu">
                    <summary aria-label={`Options for ${s.title}`}>…</summary>
                    <Confirm
                      title="Delete negotiation"
                      onConfirm={async () => {
                        await api(`/scenarios/${s.id}`, "DELETE");
                        await q.refetch();
                      }}
                    >
                      Delete “{s.title}” and its arguments? Delete its tries
                      first.
                    </Confirm>
                  </details>
                </article>
              );
            })}
          {q.data?.length === 0 && (
            <p>No negotiations yet. Start with New negotiation.</p>
          )}
        </>
      )}
    </>
  );
}
function How() {
  return (
    <>
      <h1>How it works</h1>

      <video
        controls
        preload="metadata"
        poster="/static/how-it-works/how-pick.png"
        src="/static/how-it-works.mp4"
      />
      <div className="how-steps">
        <article>
          <h2>Pick what to practise</h2>
          <p>
            Choose one of the ten examples — a raise, a better price, a client
            quote — or start your own. The set-up is pre-filled; change
            anything, then create it.
          </p>
        </article>
        <article>
          <h2>Practise the conversation</h2>
          <p>
            Send your opening message. The other side answers, and their offer
            moves when your argument moves them. Easy lasts 3 rounds, Medium 5,
            Hard 10.
          </p>
        </article>
        <article>
          <h2>See how it went</h2>
          <p>
            Close with a deal or walk away, then read the coach's feedback: what
            worked and what to try next time.
          </p>
        </article>
      </div>
      <Link className="button primary" to="/new">
        Start practising
      </Link>
    </>
  );
}
