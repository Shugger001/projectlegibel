export type ExternalStack = {
  status: string;
  execution_eligible: false;
  live_unlocked: false;
  dispatch: "NOT_ATTEMPTED";
  empirical_acceptance: false;
  libraries: {
    openbb: Library;
    gs_quant: Library;
    agent_skills: Library;
    alpaca: AlpacaLibrary;
  };
};

type Library = {
  status: string;
  execution_eligible: false;
  live_unlocked: false;
};

type AlpacaLibrary = Library & {
  orders: "REFUSED";
};

function object(value: unknown): Record<string, unknown> {
  if (!value || typeof value !== "object" || Array.isArray(value))
    throw Error("Invalid external-stack response");
  return value as Record<string, unknown>;
}

function parseLibrary(value: unknown): boolean {
  const item = object(value);
  return (
    typeof item.status === "string" &&
    item.execution_eligible === false &&
    item.live_unlocked === false
  );
}

export function parseExternalStack(value: unknown): ExternalStack {
  const data = object(value);
  const libraries = object(data.libraries);
  const alpaca = object(libraries.alpaca);
  if (
    typeof data.status !== "string" ||
    data.execution_eligible !== false ||
    data.live_unlocked !== false ||
    data.dispatch !== "NOT_ATTEMPTED" ||
    data.empirical_acceptance !== false ||
    !parseLibrary(libraries.openbb) ||
    !parseLibrary(libraries.gs_quant) ||
    !parseLibrary(libraries.agent_skills) ||
    !parseLibrary(alpaca) ||
    alpaca.orders !== "REFUSED"
  )
    throw Error("Invalid external-stack response");
  return data as ExternalStack;
}
