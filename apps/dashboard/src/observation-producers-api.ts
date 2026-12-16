export type ObservationProducers = {
  status: "OBSERVATION_ONLY";
  ingest: "TELEMETRY_ONLY";
  write: "NOT_ATTEMPTED";
  dispatch: "NOT_ATTEMPTED";
  execution_eligible: false;
  live_unlocked: false;
  empirical_acceptance: false;
  broker: Producer;
  calendar: Producer;
};

type Producer = {
  status: string;
  source: string;
  observation: string;
  last_received_at?: string | null;
  reconciliation?: "UNVERIFIED";
  execution_eligible: false;
  live_unlocked: false;
};

function object(value: unknown): Record<string, unknown> {
  if (!value || typeof value !== "object" || Array.isArray(value))
    throw Error("Invalid observation-producers response");
  return value as Record<string, unknown>;
}

function parseProducer(value: unknown): Producer {
  const data = object(value);
  if (
    typeof data.status !== "string" ||
    typeof data.source !== "string" ||
    typeof data.observation !== "string" ||
    data.execution_eligible !== false ||
    data.live_unlocked !== false ||
    (data.reconciliation !== undefined &&
      data.reconciliation !== "UNVERIFIED") ||
    (data.last_received_at !== undefined &&
      data.last_received_at !== null &&
      typeof data.last_received_at !== "string")
  )
    throw Error("Invalid observation-producers response");
  return data as Producer;
}

export function parseObservationProducers(
  value: unknown,
): ObservationProducers {
  const data = object(value);
  if (
    data.status !== "OBSERVATION_ONLY" ||
    data.ingest !== "TELEMETRY_ONLY" ||
    data.write !== "NOT_ATTEMPTED" ||
    data.dispatch !== "NOT_ATTEMPTED" ||
    data.execution_eligible !== false ||
    data.live_unlocked !== false ||
    data.empirical_acceptance !== false
  )
    throw Error("Invalid observation-producers response");
  parseProducer(data.broker);
  parseProducer(data.calendar);
  return data as ObservationProducers;
}
