export type ModelStudies = {
  status: string;
  study_count: number;
  studies: ModelStudySummary[];
  execution_eligible: false;
  live_unlocked: false;
  empirical_acceptance: false;
  inference_eligible: false;
  dispatch: "NOT_ATTEMPTED";
};

type ModelStudySummary = {
  id: number;
  study_state: string;
  validation_status: "DRAFT";
  input_sha256: string;
  implementation_sha256: string;
  artifact_sha256: string | null;
  failure_code: string | null;
  execution_eligible: false;
  inference_eligible: false;
};

function object(value: unknown): Record<string, unknown> {
  if (!value || typeof value !== "object" || Array.isArray(value))
    throw Error("Invalid model-studies response");
  return value as Record<string, unknown>;
}

function sha(value: unknown): string {
  if (typeof value !== "string" || !/^[0-9a-f]{64}$/.test(value))
    throw Error("Invalid model-studies response");
  return value;
}

export function parseModelStudies(value: unknown): ModelStudies {
  const data = object(value);
  if (
    typeof data.status !== "string" ||
    typeof data.study_count !== "number" ||
    !Number.isInteger(data.study_count) ||
    data.study_count < 0 ||
    data.execution_eligible !== false ||
    data.live_unlocked !== false ||
    data.empirical_acceptance !== false ||
    data.inference_eligible !== false ||
    data.dispatch !== "NOT_ATTEMPTED" ||
    !Array.isArray(data.studies) ||
    data.studies.length !== data.study_count
  )
    throw Error("Invalid model-studies response");
  for (const item of data.studies) {
    const study = object(item);
    if (
      typeof study.id !== "number" ||
      !Number.isInteger(study.id) ||
      study.id <= 0 ||
      typeof study.study_state !== "string" ||
      study.validation_status !== "DRAFT" ||
      study.execution_eligible !== false ||
      study.inference_eligible !== false ||
      "result" in study ||
      "report" in study ||
      "net_pnl" in study
    )
      throw Error("Invalid model-studies response");
    sha(study.input_sha256);
    sha(study.implementation_sha256);
    if (study.artifact_sha256 !== null) sha(study.artifact_sha256);
    if (study.failure_code !== null && typeof study.failure_code !== "string")
      throw Error("Invalid model-studies response");
  }
  return data as ModelStudies;
}
