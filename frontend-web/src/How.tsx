import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import "./how.css";

export default function How() {
  const [failed, setFailed] = useState(false);
  const player = useRef<HTMLVideoElement>(null);
  useEffect(() => {
    const video = player.current;
    return () => video?.pause();
  }, []);
  return (
    <div className="how-page">
      <div className="how-intro">
        <span className="how-eyebrow">
          From your first visit to coach feedback
        </span>
        <h1>How it works</h1>
        <p>
          See the real app in action, from choosing what to practise to
          finishing an Easy negotiation.
        </p>
      </div>
      <section className="how-player" aria-label="A complete Easy negotiation">
        <video
          ref={player}
          controls
          playsInline
          preload="metadata"
          poster="/static/how-it-works/poster.webp"
          aria-label="Watch the site tour and a complete three-round Easy negotiation with music"
          aria-describedby="how-video-description"
          onError={() => setFailed(true)}
        >
          <source
            src="/static/how-it-works.mp4"
            type="video/mp4"
            onError={() => setFailed(true)}
          />
          Your browser could not play the video.{" "}
          <a href="/static/how-it-works.mp4">Download the walkthrough</a>.
        </video>
        {failed && (
          <p className="how-video-error" role="status">
            The video couldn’t load. Reload the page or{" "}
            <a href="/static/how-it-works.mp4">download the walkthrough</a> to
            watch it.
          </p>
        )}
        <p id="how-video-description" className="how-video-description">
          A screen recording of the site, with on-screen explanations and
          background music. Use the player to pause, seek, adjust the volume or
          watch fullscreen.
        </p>
      </section>
      <details className="how-transcript">
        <summary>What you’ll see in the video</summary>
        <ol>
          <li>
            Arrive on Home, see the three featured examples, then press the plus
            to see more.
          </li>
          <li>
            Open My negotiations: all your negotiations live here, with filters
            for in progress, not started and finished.
          </li>
          <li>
            Create a salary negotiation, set your floor and target, and choose
            Easy for three rounds.
          </li>
          <li>
            Exchange three messages with the counterpart. Give relevant reasons
            and watch their offers.
          </li>
          <li>
            Accept the offer beside the reply box, close the try and request
            Coach feedback.
          </li>
          <li>
            Read what worked, what to try next and the review of each round.
          </li>
        </ol>
      </details>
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
      <Link className="button primary" to="/new">
        Start practising
      </Link>
    </div>
  );
}
