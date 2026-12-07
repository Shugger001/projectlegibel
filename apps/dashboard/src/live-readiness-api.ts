export type LiveReadiness = {
  phase: 11;
  status: "LIVE_LOCKED";
  live_unlocked: false;
  execution_eligible: false;
  command_channel_armed: false;
  empirical_acceptance: false;
  demo_dispatch: string;
  emergency_stop_engaged: boolean | null;
  outstanding_defects: string[];
  remaining_risks: string[];
  note: string;
  holdout: {
    completeness: string;
    status: string;
    skipped?: boolean;
    execution_eligible: false;
    empirical_acceptance: false;
  } | null;
  framework: {
    intent_lifecycle: true;
    authenticated_commands: true;
    ambiguous_no_retry: true;
    live_mode_unlock: false;
  };
};

function object(value: unknown): Record<string, unknown> {
  if (!value || typeof value !== "object" || Array.isArray(value))
    throw Error("Invalid live-readiness response");
  return value as Record<string, unknown>;
}

export function parseLiveReadiness(value: unknown): LiveReadiness {
  const data = object(value);
  const framework = object(data.framework);
  if (
    data.phase !== 11 ||
    data.status !== "LIVE_LOCKED" ||
    data.live_unlocked !== false ||
    data.execution_eligible !== false ||
    data.command_channel_armed !== false ||
    data.empirical_acceptance !== false ||
    typeof data.demo_dispatch !== "string" ||
    typeof data.note !== "string" ||
    !(
      data.emergency_stop_engaged === null ||
      typeof data.emergency_stop_engaged === "boolean"
    ) ||
    !Array.isArray(data.outstanding_defects) ||
    !data.outstanding_defects.every((item) => typeof item === "string") ||
    !Array.isArray(data.remaining_risks) ||
    !data.remaining_risks.every((item) => typeof item === "string") ||
    framework.intent_lifecycle !== true ||
    framework.authenticated_commands !== true ||
    framework.ambiguous_no_retry !== true ||
    framework.live_mode_unlock !== false
  )
    throw Error("Invalid live-readiness response");
  if (data.holdout != null) {
    const holdout = object(data.holdout);
    if (
      typeof holdout.completeness !== "string" ||
      typeof holdout.status !== "string" ||
      holdout.execution_eligible !== false ||
      holdout.empirical_acceptance !== false
    )
      throw Error("Invalid live-readiness response");
  }
  return data as LiveReadiness;
}
