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
  producers: {
    broker: ProducerObservation;
    calendar: ProducerObservation;
  };
  external_stack: {
    status: string;
    execution_eligible: false;
    live_unlocked: false;
    libraries: {
      openbb: StackLibrary;
      gs_quant: StackLibrary;
      agent_skills: StackLibrary;
      alpaca: StackLibrary;
    };
  };
  socratic_gate: {
    status: string;
    latest?: { status: string } | null;
    passing_unlocks_live: false;
    dispatch: "NOT_ATTEMPTED";
    execution_eligible: false;
    live_unlocked: false;
  };
  intent_ledger: IntentLedger;
  empirical: EmpiricalReadiness;
};

export type EmpiricalReadiness = {
  status: string;
  empirical_acceptance: false;
  execution_eligible: false;
  live_unlocked: false;
  missing: string[];
  unverified: string[];
  present_unreviewed: string[];
  requirements: Record<string, string>;
};

export type IntentLedger = {
  status: string;
  count: number;
  latest: {
    command_id: string;
    state: string;
    mode: string;
    symbol: string;
    execution_eligible: false;
    live_unlocked: false;
  } | null;
  dispatch: "NOT_ATTEMPTED";
  execution_eligible: false;
  live_unlocked: false;
};

type StackLibrary = {
  status: string;
  execution_eligible: false;
  live_unlocked: false;
};

type ProducerObservation = {
  status: string;
  observation?: string;
  execution_eligible: false;
  live_unlocked: false;
};

function parseStack(value: unknown): boolean {
  const data = object(value);
  const libraries = object(data.libraries);
  return (
    typeof data.status === "string" &&
    data.execution_eligible === false &&
    data.live_unlocked === false &&
    ["openbb", "gs_quant", "agent_skills", "alpaca"].every((name) => {
      const item = object(libraries[name]);
      return (
        typeof item.status === "string" &&
        item.execution_eligible === false &&
        item.live_unlocked === false
      );
    })
  );
}

export function parseEmpiricalReadiness(value: unknown): EmpiricalReadiness {
  const data = object(value);
  if (
    typeof data.status !== "string" ||
    data.empirical_acceptance !== false ||
    data.execution_eligible !== false ||
    data.live_unlocked !== false ||
    !Array.isArray(data.missing) ||
    !data.missing.every((item) => typeof item === "string") ||
    !Array.isArray(data.unverified) ||
    !data.unverified.every((item) => typeof item === "string") ||
    !Array.isArray(data.present_unreviewed) ||
    !data.present_unreviewed.every((item) => typeof item === "string") ||
    !Object.values(object(data.requirements)).every(
      (item) => typeof item === "string",
    )
  )
    throw Error("Invalid empirical readiness");
  return data as EmpiricalReadiness;
}

export function parseIntentLedger(value: unknown): IntentLedger {
  const data = object(value);
  if (
    typeof data.status !== "string" ||
    typeof data.count !== "number" ||
    !Number.isInteger(data.count) ||
    (data.count as number) < 0 ||
    data.dispatch !== "NOT_ATTEMPTED" ||
    data.execution_eligible !== false ||
    data.live_unlocked !== false
  )
    throw Error("Invalid intent ledger");
  if (data.latest != null) {
    const latest = object(data.latest);
    if (
      typeof latest.command_id !== "string" ||
      typeof latest.state !== "string" ||
      typeof latest.mode !== "string" ||
      typeof latest.symbol !== "string" ||
      latest.execution_eligible !== false ||
      latest.live_unlocked !== false
    )
      throw Error("Invalid intent ledger");
  }
  return data as IntentLedger;
}

function parseSocratic(value: unknown): boolean {
  const data = object(value);
  return (
    typeof data.status === "string" &&
    data.passing_unlocks_live === false &&
    data.dispatch === "NOT_ATTEMPTED" &&
    data.execution_eligible === false &&
    data.live_unlocked === false
  );
}

function parseProducer(value: unknown): value is ProducerObservation {
  const data = object(value);
  return (
    typeof data.status === "string" &&
    data.execution_eligible === false &&
    data.live_unlocked === false
  );
}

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
    framework.live_mode_unlock !== false ||
    !parseProducer(object(data.producers).broker) ||
    !parseProducer(object(data.producers).calendar) ||
    !parseSocratic(data.socratic_gate) ||
    !parseStack(data.external_stack) ||
    !parseIntentLedger(data.intent_ledger) ||
    !parseEmpiricalReadiness(data.empirical)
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
