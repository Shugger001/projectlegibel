export type CommandChannel = {
  status: "CHANNEL_NOT_ARMED";
  channel_armed: false;
  journal: string;
  seen_commands: number;
  dispatched: false;
  broker_contacted: false;
  execution_eligible: false;
  live_unlocked: false;
  dispatch: "NOT_ATTEMPTED";
  reason: "CHANNEL_NOT_ARMED";
};

function object(value: unknown): Record<string, unknown> {
  if (!value || typeof value !== "object" || Array.isArray(value))
    throw Error("Invalid command-channel response");
  return value as Record<string, unknown>;
}

export function parseCommandChannel(value: unknown): CommandChannel {
  const data = object(value);
  if (
    data.status !== "CHANNEL_NOT_ARMED" ||
    data.channel_armed !== false ||
    data.dispatched !== false ||
    data.broker_contacted !== false ||
    data.execution_eligible !== false ||
    data.live_unlocked !== false ||
    data.dispatch !== "NOT_ATTEMPTED" ||
    data.reason !== "CHANNEL_NOT_ARMED" ||
    typeof data.journal !== "string" ||
    typeof data.seen_commands !== "number" ||
    !Number.isInteger(data.seen_commands) ||
    (data.seen_commands as number) < 0
  )
    throw Error("Invalid command-channel response");
  return data as CommandChannel;
}
