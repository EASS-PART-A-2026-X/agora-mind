import type { Health } from "./types";

export default function ServiceNotice({ health }: { health?: Health }) {
  const service = health?.ai_service;
  if (!service?.available || service.reason !== "local_fallback") return null;
  return (
    <div className="notice service-load" role="status">
      <strong>The servers are busy.</strong> We’re using Gemma as a backup, so
      replies and coach feedback may take longer than usual. Please keep this
      page open while you wait.
    </div>
  );
}
