export type OperatorSection = {
  name: string;
  state: string;
  evidence: string;
  blocker: string;
  next_action: string;
  requires_operator: boolean;
  execution_eligible: false;
  live_unlocked: false;
  empirical_acceptance: false;
};

export type OperatorReadiness = {
  status: "OPERATOR_READINESS";
  execution_eligible: false;
  live_unlocked: false;
  empirical_acceptance: false;
  dispatch: "NOT_ATTEMPTED";
  command_channel_armed: false;
  sections: OperatorSection[];
  empirical_items: {
    requirement: string;
    state: string;
    next_action: string;
    requires_operator: true;
    empirical_acceptance: false;
  }[];
  session: {
    observation_current: boolean;
    last_telemetry_state: string | null;
    last_inventory_state: string | null;
    last_telemetry_at: string | null;
    last_inventory_at: string | null;
    sender_started: false;
    execution_eligible: false;
    live_unlocked: false;
  };
};

function object(value: unknown): Record<string, unknown> {
  if (!value || typeof value !== "object" || Array.isArray(value))
    throw Error("Invalid operator-readiness response");
  return value as Record<string, unknown>;
}

function parseSection(value: unknown): OperatorSection {
  const data = object(value);
  if (
    typeof data.name !== "string" ||
    typeof data.state !== "string" ||
    typeof data.evidence !== "string" ||
    typeof data.blocker !== "string" ||
    typeof data.next_action !== "string" ||
    typeof data.requires_operator !== "boolean" ||
    data.execution_eligible !== false ||
    data.live_unlocked !== false ||
    data.empirical_acceptance !== false
  )
    throw Error("Invalid operator-readiness section");
  return data as OperatorSection;
}

export function parseOperatorReadiness(value: unknown): OperatorReadiness {
  const data = object(value);
  if (
    data.status !== "OPERATOR_READINESS" ||
    data.execution_eligible !== false ||
    data.live_unlocked !== false ||
    data.empirical_acceptance !== false ||
    data.dispatch !== "NOT_ATTEMPTED" ||
    data.command_channel_armed !== false ||
    !Array.isArray(data.sections) ||
    !Array.isArray(data.empirical_items)
  )
    throw Error("Invalid operator-readiness response");
  data.sections.forEach(parseSection);
  const session = object(data.session);
  if (
    typeof session.observation_current !== "boolean" ||
    session.sender_started !== false ||
    session.execution_eligible !== false ||
    session.live_unlocked !== false
  )
    throw Error("Invalid operator-readiness session");
  for (const item of data.empirical_items) {
    const row = object(item);
    if (
      typeof row.requirement !== "string" ||
      typeof row.state !== "string" ||
      typeof row.next_action !== "string" ||
      row.requires_operator !== true ||
      row.empirical_acceptance !== false
    )
      throw Error("Invalid operator-readiness item");
  }
  return data as OperatorReadiness;
}
