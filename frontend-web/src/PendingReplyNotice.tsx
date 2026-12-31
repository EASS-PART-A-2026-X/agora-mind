import { useEffect, useState } from "react";

export default function PendingReplyNotice({ pending }: { pending: boolean }) {
  const [seconds, setSeconds] = useState(0);
  useEffect(() => {
    setSeconds(0);
    if (!pending) return;
    const started = Date.now();
    const timer = window.setInterval(() => {
      setSeconds(Math.floor((Date.now() - started) / 1000));
    }, 1000);
    return () => window.clearInterval(timer);
  }, [pending]);
  if (!pending || seconds < 8) return null;
  return (
    <p className="pending-reply" role="status">
      The AI is taking longer than usual. Your message is still being processed.
      Please wait before sending it again.
      <span aria-hidden="true"> ({seconds} seconds)</span>
    </p>
  );
}
