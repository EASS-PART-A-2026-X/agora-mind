import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import "./how.css";

const rounds = [
  {
    title: "Open with a clear request",
    tactic: "Make your goal specific",
    you: "I’d like to discuss moving my monthly salary from 18,000 to 21,000. Can we find a package that reflects the work I’m taking on?",
    them: "I’m open to discussing it, but for now I can offer 18,000 per month.",
    offer: "18,000",
    note: "Your opening sets the topic. Round 1 starts at the current terms; asking for a higher number alone does not earn a concession.",
  },
  {
    title: "Give evidence that matters",
    tactic: "Connect your contribution to their interests",
    you: "Over the last quarter, I took ownership of onboarding and cut setup time by 30%. Keeping that responsibility with me would help the team bring new clients on faster.",
    them: "That improvement makes a stronger case for an increase. I can move to 19,300 per month.",
    offer: "19,300",
    note: "A concrete result is more persuasive than repeating your request. Here, a strong argument moves the counterpart toward better terms.",
  },
  {
    title: "Offer a practical next step",
    tactic: "Make the value of agreement clear",
    you: "I can also document the onboarding process and train a backup this quarter, so the team can scale without depending on one person. Could we agree on 20,000 with those responsibilities?",
    them: "The documentation and training would help the team. I can offer 20,000 per month; this is as far as I can go.",
    offer: "20,000",
    note: "You add a useful commitment instead of repeating old evidence. This example reaches a final offer on round 3, the last round on Easy.",
  },
];
const chapters = [
  "Prepare",
  "Round 1",
  "Round 2",
  "Round 3",
  "Decide",
  "Coach feedback",
];
const descriptions = [
  "Choose a situation, set your target and floor, and prepare a reason the other side should care about. Your floor is the least you would accept.",
  ...rounds.map((round) => round.note),
  "The offer is above your floor, although it is below your target. Accept the latest offer or walk away. A deal uses the terms already on the table.",
  "After closing, request coach feedback. Review the tactic used in each round, what worked, what you missed and one concrete change for your next try.",
];

export default function How() {
  const [step, setStep] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [musicEnabled, setMusicEnabled] = useState(true);
  const [musicError, setMusicError] = useState(false);
  const music = useRef<HTMLAudioElement>(null);
  function startMusic() {
    const track = music.current;
    if (!track) return;
    track.volume = 0.35;
    setMusicError(false);
    // Start from the click handler so browsers allow user-initiated audio.
    void track.play().catch((error: unknown) => {
      if (error instanceof DOMException && error.name === "AbortError") return;
      setMusicEnabled(false);
      setMusicError(true);
    });
  }
  useEffect(() => {
    if (!playing) music.current?.pause();
  }, [playing]);
  useLayoutEffect(() => {
    const track = music.current;
    return () => track?.pause();
  }, []);
  useEffect(() => {
    if (!playing) return;
    const timer = window.setTimeout(() => {
      if (step === chapters.length - 1) setPlaying(false);
      else setStep(step + 1);
    }, 20000);
    return () => window.clearTimeout(timer);
  }, [playing, step]);
  const round = rounds[step - 1];
  return (
    <div className="how-page">
      <div className="how-intro">
        <span className="how-eyebrow">A guided first conversation</span>
        <h1>How it works</h1>
        <p>
          Prepare your case. Practise saying it. Learn what moves the other
          side.
        </p>
      </div>
      <section className="how-player" aria-label="Guided Easy negotiation">
        <audio
          ref={music}
          src="/static/audio/how-it-works.mp3"
          preload="none"
          loop
          muted={!musicEnabled}
          onError={() => {
            setMusicEnabled(false);
            setMusicError(true);
          }}
        />
        <div className="how-toolbar">
          <div>
            <strong>A raise conversation</strong>
            <span className="how-level">Easy · 3 rounds</span>
          </div>
          <div className="how-playback-controls">
            <button
              onClick={() => {
                if (playing) music.current?.pause();
                else {
                  if (step === chapters.length - 1) {
                    setStep(0);
                    if (music.current) music.current.currentTime = 0;
                  }
                  if (musicEnabled) startMusic();
                }
                setPlaying(!playing);
              }}
            >
              {playing ? "Pause walkthrough" : "Play walkthrough"}
            </button>
            <button
              aria-pressed={musicEnabled}
              onClick={() => {
                setMusicEnabled(!musicEnabled);
                if (musicEnabled) music.current?.pause();
                else if (playing) startMusic();
              }}
            >
              {musicEnabled ? "Mute music" : "Enable music"}
            </button>
          </div>
        </div>
        {musicError && (
          <p className="how-audio-error" role="status">
            Background music couldn’t play. You can continue the walkthrough or
            choose Enable music to try again.
          </p>
        )}
        <nav className="how-chapters" aria-label="Walkthrough chapters">
          {chapters.map((chapter, i) => (
            <button
              key={chapter}
              aria-current={step === i ? "step" : undefined}
              onClick={() => {
                setStep(i);
                setPlaying(false);
              }}
            >
              <span>{String(i + 1).padStart(2, "0")}</span>
              {chapter}
            </button>
          ))}
        </nav>
        <div className="how-stage" aria-live="polite" aria-atomic="true">
          <span className="how-eyebrow">
            {step === 0
              ? "Before you begin"
              : step < 4
                ? `Round ${step} of 3`
                : "After the conversation"}
          </span>
          <h2>
            {round?.title ||
              (step === 0
                ? "Know what you’re asking for"
                : step === 4
                  ? "Choose whether to make a deal"
                  : "Turn practice into progress")}
          </h2>
          {step === 0 && (
            <>
              <p>
                You’re asking Alex, your manager, for a raise after taking on
                more responsibility.
              </p>
              <dl className="how-terms">
                <div>
                  <dt>Current monthly salary</dt>
                  <dd>18,000</dd>
                </div>
                <div>
                  <dt>Your floor</dt>
                  <dd>19,500</dd>
                </div>
                <div>
                  <dt>Your target</dt>
                  <dd>21,000</dd>
                </div>
              </dl>
              <aside className="how-tip">
                <strong>Your main point</strong>
                <p>
                  Show how your onboarding improvements help the team, then
                  connect your request to the responsibilities you can own.
                </p>
              </aside>
            </>
          )}
          {round && (
            <div className="how-conversation">
              <div className="bubble you">
                <strong>You</strong>
                <p>{round.you}</p>
              </div>
              <div className="bubble them">
                <strong>Alex · Your manager</strong>
                <p>{round.them}</p>
              </div>
              <div className="how-offer">
                <span>Monthly salary on the table</span>
                <strong>{round.offer}</strong>
              </div>
              <p className="how-tactic">{round.tactic}</p>
            </div>
          )}
          {step === 4 && (
            <>
              <div className="how-deal">
                <span>Example deal · monthly salary</span>
                <strong>20,000</strong>
                <p>Above your floor of 19,500</p>
              </div>
              <p>
                You accept Alex’s latest offer. You didn’t reach 21,000, but the
                agreement meets the minimum you set before the conversation.
              </p>
              <aside className="how-tip">
                In your own practice, you can also walk away. Close the try
                before requesting feedback or reviewing the outcome.
              </aside>
            </>
          )}
          {step === 5 && (
            <div className="how-feedback">
              <div className="how-coach">
                <img src="/static/avatars/coach.png" alt="" />
                <div>
                  <strong>Your coach</strong>
                  <p>A closer look at this conversation</p>
                </div>
              </div>
              <ol>
                {rounds.map((r, i) => (
                  <li key={r.title}>
                    <strong>
                      Round {i + 1} · {r.tactic}
                    </strong>
                    <p>
                      {
                        [
                          "You named a clear target and invited a discussion. Add your strongest evidence sooner to make the opening more convincing.",
                          "Your 30% improvement gave the manager a concrete reason to reconsider. Linking it to client onboarding made the benefit relevant to them.",
                          "Offering documentation and backup training addressed continuity for the team. You gave a reason for agreement beyond your personal goal.",
                        ][i]
                      }
                    </p>
                  </li>
                ))}
              </ol>
              <div className="how-tip">
                <strong>What worked</strong>
                <p>
                  Specific evidence and a useful commitment helped you improve
                  the offer.
                </p>
                <strong>What you missed</strong>
                <p>
                  You could have asked what would make the full target possible,
                  such as a later review tied to agreed results.
                </p>
                <strong>Next try</strong>
                <p>
                  Lead with your strongest result, then ask: “What would you
                  need to see to support 21,000?”
                </p>
              </div>
            </div>
          )}
        </div>
        <div className="how-caption">
          <span className="how-eyebrow">Why this matters</span>
          <p>{descriptions[step]}</p>
        </div>
        <div className="how-controls">
          <button
            disabled={step === 0}
            onClick={() => {
              setStep(step - 1);
              setPlaying(false);
            }}
          >
            Previous
          </button>
          <span>
            {step + 1} / {chapters.length}
            {playing
              ? " · advances every 20 seconds"
              : " · explore at your pace"}
          </span>
          <button
            disabled={step === chapters.length - 1}
            onClick={() => {
              setStep(step + 1);
              setPlaying(false);
            }}
          >
            Next
          </button>
        </div>
      </section>
      <p className="how-disclaimer">
        Illustrative walkthrough with sample offers and feedback. Your
        counterpart’s responses and results will vary. Strong arguments improve
        your chances; they do not guarantee your target.
      </p>
      <div className="how-steps">
        <article>
          <h2>Make it yours</h2>
          <p>
            Choose an example or create a negotiation. Set the terms, your floor
            and target, and the counterpart’s role and traits.
          </p>
        </article>
        <article>
          <h2>Practise with purpose</h2>
          <p>
            Easy has 3 rounds, Medium 5 and Hard 10. Give relevant reasons,
            respond to objections and watch the offer change when your case
            persuades them.
          </p>
        </article>
        <article>
          <h2>Try a better approach</h2>
          <p>
            Review the outcome and coach feedback after closing. Branch from an
            earlier round to try different words, or start another try.
          </p>
        </article>
      </div>
      <Link
        className="button primary"
        to="/new"
        onClick={() => music.current?.pause()}
      >
        Start practising
      </Link>
    </div>
  );
}
