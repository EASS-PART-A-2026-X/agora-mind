import { execFileSync } from "node:child_process";
export default function guard() {
  const rows = JSON.parse(
    execFileSync("docker", ["inspect", "agora-e2e-backend-1"], {
      encoding: "utf8",
    }),
  );
  const c = rows[0];
  if (
    c.Config.Labels["com.docker.compose.project"] !== "agora-e2e" ||
    !c.Mounts.some(
      (m: { Type: string; Destination: string }) =>
        m.Type === "tmpfs" && m.Destination === "/app/data",
    )
  )
    throw new Error("Browser tests require agora-e2e and its tmpfs database.");
}
