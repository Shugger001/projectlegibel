export type DispatchFreeze = {
  status: string;
  ambiguous_count: number;
  unacked_count: number;
  latest_command_id: string | null;
  latest_state: string | null;
  retry_permitted: false;
  execution_eligible: false;
  live_unlocked: false;
  dispatch: "NOT_ATTEMPTED";
  reconciliation: "UNVERIFIED";
};

function object(value: unknown): Record<string, unknown> {
  if (!value || typeof value !== "object" || Array.isArray(value))
    throw Error("Invalid dispatch-freeze response");
  return value as Record<string, unknown>;
}

export function parseDispatchFreeze(value: unknown): DispatchFreeze {
  const data = object(value);
  if (
    typeof data.status !== "string" ||
    typeof data.ambiguous_count !== "number" ||
    !Number.isInteger(data.ambiguous_count) ||
    (data.ambiguous_count as number) < 0 ||
    typeof data.unacked_count !== "number" ||
    !Number.isInteger(data.unacked_count) ||
    (data.unacked_count as number) < 0 ||
    !(
      data.latest_command_id === null ||
      typeof data.latest_command_id === "string"
    ) ||
    !(data.latest_state === null || typeof data.latest_state === "string") ||
    data.retry_permitted !== false ||
    data.execution_eligible !== false ||
    data.live_unlocked !== false ||
    data.dispatch !== "NOT_ATTEMPTED" ||
    data.reconciliation !== "UNVERIFIED"
  )
    throw Error("Invalid dispatch-freeze response");
  return data as DispatchFreeze;
}
