export type RuntimeStatus = {
  phase: string;
  checked_at: string | null;
  services: Record<
    string,
    { state: string; restarts: number; listening: boolean }
  >;
  execution_eligible: false;
};
export function parseRuntime(value: unknown): RuntimeStatus {
  if (!value || typeof value !== "object" || Array.isArray(value))
    throw Error("Invalid runtime status");
  const d = value as Record<string, unknown>;
  if (
    ![
      "NOT_MANAGED",
      "STOPPED_OR_STALE",
      "BLOCKED_PORTS",
      "PREPARING_DATABASE",
      "RUNNING",
      "NEEDS_ATTENTION",
      "STARTUP_OR_SUPERVISION_FAILED",
      "STOPPED",
    ].includes(d.phase as string) ||
    d.execution_eligible !== false ||
    !(
      d.checked_at === null ||
      (typeof d.checked_at === "string" &&
        Number.isFinite(Date.parse(d.checked_at)))
    ) ||
    !d.services ||
    typeof d.services !== "object" ||
    Array.isArray(d.services)
  )
    throw Error("Invalid runtime status");
  for (const [name, raw] of Object.entries(d.services)) {
    if (
      !["api", "dashboard", "receiver"].includes(name) ||
      !raw ||
      typeof raw !== "object" ||
      Array.isArray(raw)
    )
      throw Error("Invalid service");
    const s = raw as Record<string, unknown>;
    if (
      ![
        "STARTING",
        "RUNNING",
        "RECOVERING",
        "RESTART_LIMIT",
        "PORT_UNAVAILABLE",
        "STOPPED",
      ].includes(s.state as string) ||
      !Number.isInteger(s.restarts) ||
      (s.restarts as number) < 0 ||
      typeof s.listening !== "boolean"
    )
      throw Error("Invalid service status");
  }
  if (
    d.phase === "RUNNING" &&
    (!d.checked_at ||
      Object.keys(d.services).length !== 3 ||
      !Object.values(d.services).every((raw) => {
        const s = raw as Record<string, unknown>;
        return s.state === "RUNNING" && s.listening === true;
      }))
  )
    throw Error("Missing runtime readiness");
  return d as RuntimeStatus;
}
