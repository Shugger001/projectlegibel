export type SocraticQuestion = {
  id: string;
  prompt: string;
};

export type SocraticQuestions = {
  status: "SOCRATIC_GATE";
  questions: SocraticQuestion[];
  passing_unlocks_live: false;
  dispatch: "NOT_ATTEMPTED";
  execution_eligible: false;
  live_unlocked: false;
  note: string;
};

export type SocraticReview = {
  status: string;
  command_id: string;
  reason_codes: string[];
  passing_unlocks_live: false;
  dispatch: "NOT_ATTEMPTED";
  execution_eligible: false;
  live_unlocked: false;
  note: string;
};

function object(value: unknown): Record<string, unknown> {
  if (!value || typeof value !== "object" || Array.isArray(value))
    throw Error("Invalid socratic response");
  return value as Record<string, unknown>;
}

function locked(data: Record<string, unknown>): boolean {
  return (
    data.passing_unlocks_live === false &&
    data.dispatch === "NOT_ATTEMPTED" &&
    data.execution_eligible === false &&
    data.live_unlocked === false
  );
}

export function parseSocraticQuestions(value: unknown): SocraticQuestions {
  const data = object(value);
  if (
    data.status !== "SOCRATIC_GATE" ||
    typeof data.note !== "string" ||
    !locked(data) ||
    !Array.isArray(data.questions) ||
    data.questions.length < 1 ||
    !data.questions.every((item) => {
      const row = object(item);
      return typeof row.id === "string" && typeof row.prompt === "string";
    })
  )
    throw Error("Invalid socratic questions");
  return data as SocraticQuestions;
}

export function parseSocraticReview(value: unknown): SocraticReview {
  const data = object(value);
  if (
    typeof data.status !== "string" ||
    typeof data.command_id !== "string" ||
    typeof data.note !== "string" ||
    !locked(data) ||
    !Array.isArray(data.reason_codes) ||
    !data.reason_codes.every((item) => typeof item === "string")
  )
    throw Error("Invalid socratic review");
  return data as SocraticReview;
}
