# Phase 7: offline machine-learning research

Initial software is implemented; Phase 7 empirical/model acceptance is incomplete. No genuine model has been trained, registered, approved or activated. Test-only fitting occurs in temporary unit-test directories and is not market evidence.

## Candidate features

`candidate_features` consumes an existing technical strategy signal and its historical context. Its six ordered features are one-bar return, three-bar return, last candle range divided by close, body divided by close, closing spread divided by close, and BUY/SELL direction. Every supplied candle must be completed, contiguous, paired BID/ASK and available by the decision. Signal/context decisions and symbols must agree. No label or future outcome is consumed by feature extraction.

The initial model is a deterministic logistic classifier. Standardization means/scales are fitted only on TRAIN. Constant columns receive a safe scale floor. Full-batch gradient descent starts at zero with fixed hyperparameters and L2 regularization. No additional dependency, remote model call, randomness, online retraining or pickled executable model is used.

## Reviewed labels and chronological evaluation

Training consumes explicitly reviewed candidate outcomes. The target description must define the exact outcome, holding policy, costs, unit, sizing convention and source. Positive reviewed net outcomes are class 1; zero and negative outcomes are class 0. A declared target is not proof of its validity. Do not use arbitrary future price direction as a label while describing the model as predicting net strategy profitability.

Each sample has a unique ID, dataset identity, aware decision and label-availability timestamps, six features and an exact Decimal net outcome. Samples must be strictly chronological. TRAIN, VALIDATION and TEST must be disjoint and chronological. Samples whose labels were unavailable before the corresponding split end are purged. At least 20 usable samples are required in each partition, and training requires both classes. Only training fits weights and scaling. The fixed .5 filter threshold is not tuned on validation or test. More rigorous model selection, independent held-out release governance and larger sample acceptance criteria remain to be added before any model approval.

Evaluation reports precision, recall, Brier score, log loss and ten reliability bins, with unavailable ratios when denominators are empty. The model-filtered sample outcomes are compared with accepting every technical candidate, the rule-only baseline. Mean reviewed outcome, sample count and profit factor are reported for these candidate sets. They are not a reconciled portfolio simulation: overlapping candidates, sizing and filtering change actual exposure. Maximum portfolio drawdown and deployable expectancy must be evaluated through an integrated, supported Phase 6 experiment. Scores are unvalidated estimates, not guarantees of profit or proven calibrated probabilities.

## Versioned offline artifacts

```sh
.venv/bin/python scripts/train_offline_model.py --samples REVIEWED_ARCHIVE_JSON --sha256 EXPECTED_SHA256 --release-test
```

The input JSON contains:

- `dataset_identity`: the historical dataset SHA-256;
- `target_description`, `provenance`, and explicit `label_review_attested: true`;
- UTC `train_start`, `train_end`, `validation_start`, `validation_end`, `test_start`, `test_end`;
- `samples`: 60–10,000 objects with `sample_id`, UTC `decision_at`, UTC `label_available_at`, six finite numeric `features`, and decimal-string `net_outcome`.

Input size is limited to 25 MiB. The exact file hash must match. A reviewer attestation/hash is not independent authentication of outcomes or feature lineage. An eventual trusted export from the historical experiment store must establish that lineage. The raw archive remains the reproducible source; preserve it and its rights/provenance records.

Artifacts are data-only JSON under `.local/models`, versioned by SHA-256 of canonical content and including source-file hashes, input hash, model parameters, split membership, evaluation and restrictions. Publication is atomic; repeat saves verify existing content. Corrupt existing artifacts are rejected. No automatic database registration or trading activation is provided. Exit 0 means a DRAFT research artifact was created, not that a model was approved.

## Remaining Phase 7 acceptance

Genuine licensed inputs and reviewed candidate labels are absent. Verified feature/label export and instrument/UTC-bucket/volatility segmentation software are available. Genuine source/label authentication, actual session metadata where required, integrated out-of-sample portfolio evaluation, model sensitivity/walk-forward comparisons, explicit approval governance and independent calibration acceptance remain necessary. Until those are complete, this model cannot satisfy the risk engine's strategy/model approval gate. Trading and emergency safety controls remain unchanged.

## Export labels from conditional research records

New Phase 6 simulation reports retain a parallel originating signal and label-availability timestamp for each closed simulated trade. The availability timestamp is the latest source availability of candles consumed during that position. This prevents a delayed outcome from entering an earlier training partition.

```sh
.venv/bin/python scripts/export_model_samples.py --run TRAIN_RUN_ID --run VALIDATION_RUN_ID --run TEST_RUN_ID --splits SPLIT_BOUNDARIES_JSON --output UNREVIEWED_ARCHIVE_JSON
```

The split JSON supplies exactly the six UTC fields `train_start`, `train_end`, `validation_start`, `validation_end`, `test_start`, `test_end`. Source records must be conditional rule-only TRAIN/VALIDATION/TEST runs with matching dataset/configuration/cost scope and source split membership. Walk-forward/sensitivity mixtures and duplicate candidates are rejected. At least 60 total exported candidates are required by the archive schema; the trainer separately requires 20 usable examples per split after label purging. Small samples fail rather than being padded.

The command checks database report/input agreement with the immutable artifact, verifies its content hash, finds the accepted source dataset by its identity, and reconstructs the original signal and features using only source candles available at each decision. It refuses old reports without exact signal/outcome lineage, missing source archives, incomplete or blocked runs, mismatched symbols/configurations and inconsistent trade timing/accounting. A matching hash proves integrity, not authentic broker fills. The source outcomes remain conditional simulations.

Exports are published atomically without replacing existing files. They carry the source artifact identities, their own SHA-256 and `label_review_attested: false`. Review the target definition, source rights/provenance, label costs, sizing, feature lineage, split design and candidate-selection bias before attesting a copy and pinning its new hash for offline training. Only already-executed, risk-eligible rule candidates are represented; rejected/unexecuted setups are not invented or automatically labeled. A classifier learned from this subset cannot be claimed valid on all technical candidates without further evidence.

This exporter provides recorded experiment-to-feature lineage. It does not independently authenticate news, contract or model approval flags, solve initial research approval policy, activate a model or establish portfolio performance. Trusted real-data generation, segmented evaluation and integrated portfolio acceptance remain outstanding.

## Segmented evaluation and evidence screening

Reports now include per-instrument, fixed UTC time-bucket and volatility-regime diagnostics for each chronological split. Reviewed samples accept an optional `symbol`; verified experiment exports fill it from the historical manifest. Legacy archives default to `UNSPECIFIED`, which blocks the scope screen. A single dataset cannot claim multiple instruments.

Time buckets are UTC 00:00–08:00, 08:00–16:00 and 16:00–24:00. These are reproducible time-of-day groups, not exchange sessions or DST-adjusted London/New York classifications. Actual session/provider metadata remains a separate requirement where intended use depends on it.

Volatility uses the existing candle range/close feature. Low/middle/high cutoffs are empirical one-third and two-thirds order statistics fitted on TRAIN only and frozen for VALIDATION/TEST. Ties can leave groups empty; empty diagnostics are unavailable and scope coverage fails rather than inventing observations. Held-out data never changes the model, volatility thresholds or training-prevalence baseline. Each group reports model calibration/classification, a constant training-prevalence score baseline, filtered reviewed outcomes and the rule-only accept-all outcomes. Aggregate group totals must match their split.

Calibration reporting adds weighted ten-bin expected calibration error and explicit positive/negative counts. Brier comparisons use the frozen training class prevalence as a simple score baseline; they do not treat the rule-only strategy as a calibrated probability model. Calibration diagnostics do not fit a calibrator or certify reliability.

Every training artifact now includes `evidence_screen`, with a versioned heuristic research policy. Default checks require at least 100 candidates in each out-of-sample split, 20 examples of each class, 30 accepted candidates, 30 observations per instrument/time/volatility group, Brier score at most .25, expected calibration error at most .10, and strictly better aggregate Brier score than the training-prevalence baseline. Segment diagnostics must also meet the Brier/calibration thresholds. Malformed/nonfinite diagnostics, inconsistent counts, unknown scope and missing categories fail closed.

These numeric thresholds are transparent engineering screens, not statistical confidence bounds or independently justified financial acceptance criteria. They require independent review for the intended target and sampling design. A successful screen returns `STATISTICAL_SCREEN_ONLY`; otherwise it returns `INSUFFICIENT_STATISTICAL_EVIDENCE`. Both keep `validation_status: DRAFT`, `approval_granted: false` and `execution_eligible: false`. Source/label authentication, frozen holdout governance, integrated out-of-sample portfolio validation and explicit model approval remain mandatory. No API or command in this increment grants approval.

## Development-only model walk-forward runs

```sh
.venv/bin/python scripts/train_offline_model.py --samples REVIEWED_ARCHIVE_JSON --sha256 EXPECTED_SHA256 --walk-plan MODEL_WALK_PLAN_JSON
```

With `--walk-plan`, the command produces a DRAFT walk-forward research artifact instead of the ordinary one-model TRAIN/VALIDATION/final-TEST report. It does not score the archive's reserved final test interval. The plan must lie wholly between the archive's training start and validation end, before final-test start.

The plan JSON declares UTC `start`, `end`; integer `training_seconds`, `validation_seconds`, `evaluation_seconds`, `step_seconds`, `embargo_seconds`, and `label_horizon_seconds`. Each fold contains a rolling training window, an embargo, a validation window, another embargo, and an evaluation window. Step must be at least evaluation duration so scored evaluation intervals cannot overlap. Only complete folds are included, with a maximum of 50 and a period of at most 366 days. Declared horizon must cover the availability delay of every included candidate label, and embargo must cover that horizon. Each partition still needs at least 20 usable labeled candidates; no incomplete fold is padded or silently dropped after fitting.

Every fold fits its own model, standardization statistics, training-prevalence comparator and volatility cutoffs using its own training partition. Label availability is purged at partition ends. Fixed hyperparameters and the fixed .5 filter threshold are unchanged. Fold validation/evaluation diagnostics and scope screens use the existing baseline comparisons and segmentation. The result records every fold's parameters, exact sample membership, diagnostics, restrictions and count of unique evaluated candidates. No candidate can be scored in two evaluation windows.

A fold's nested `TEST` key means its later development evaluation window, not the reserved final holdout. Earlier evaluation observations may enter a later rolling training window only after they have become available, which is ordinary offline rolling evaluation. No online retraining, automatic model selection, live inference, final-test release or approval is implemented by this mode. Artifact hashes include the full canonical plan, input identity and source implementation hashes. Synthetic tests confirm that changing final-test data leaves all fold reports unchanged and changing later development data leaves earlier fold reports unchanged.

This adds model walk-forward software. Genuine reviewed data, frozen final-holdout governance, model/strategy portfolio re-evaluation with supported execution/cost assumptions, and independent approval remain pending. A DRAFT walk-forward artifact does not satisfy the central risk engine's model-approval requirement.

## Frozen model versus rule-only portfolio research

The Phase 6 backtest command now accepts paired `--model DRAFT_ARTIFACT_JSON --model-sha256 EXACT_HASH`. It records an ordinary rule-only case and a separate `MODEL_FILTERED_...` case for each requested window. Costs, historical market data, initial balance and risk policy are identical; each case has a fresh central risk gate and independent portfolio path. Model parameters remain fixed. Model artifact identity is stored in filtered case inputs and filter decisions are retained in reports.

The loader accepts only the supported single-model DRAFT JSON schema, exact feature order, finite parameters with valid positive scales, one explicit instrument and the matching dataset identity. Feature/model implementation hashes must match the current implementation. Pickles, unsupported statuses, unspecified scope and walk-forward bundles without a selected frozen model are rejected. Each evaluation window must start after every TRAIN/VALIDATION/TEST window already scored in that model artifact. This conservative rule prevents reusing a model's already-observed holdout as fresh portfolio evidence. It does not independently prove that humans never tuned using that period.

At each technical decision, inference regenerates only available completed-candle features. A fixed score threshold .5 can reject a setup. Missing scope, invalid or nonfinite output, malformed decisions and inference errors reject the candidate and withhold the financial summary. Accepted filter scores still pass through the same central pre-trade risk evaluator before any simulated entry. A filter cannot approve risk, suppress stop/loss controls, manufacture news clearance or grant execution permission. All reports remain conditional offline research.

Reports separate technical candidate count, model-filter rejection count, ordinary blocked entry count and model score/reason diagnostics. A legitimate reject-all filter produces no invented trades. Rule-only and filtered simulations can follow different position/equity paths. Historical account evidence must agree with each path; incompatible evidence blocks the affected case rather than pretending that one historical account snapshot proves both counterfactual portfolios. Trusted path-specific simulated account evidence and independent validation remain necessary for empirical acceptance.

Held-out release identities now bind the frozen model (when used) and the numerical simulation/feature implementation. Changing a previously frozen implementation/model cannot silently reuse that workflow holdout. Local artifacts include source implementation hashes for inference and feature calculation. Model-filtered outcomes are explicitly barred from the rule-only label exporter, preventing unreviewed self-training through recycled filtered labels.

This comparison does not register or approve a model, bind a DRAFT artifact to production approval records, fit probabilities online or establish broker profitability. A supplied historical approval flag cannot promote this DRAFT artifact. Deployment still requires genuine data/label provenance, path-specific portfolio validation, reviewed holdout governance and an explicit independent approval mechanism.

## Persistent final-test studies

The supported single-model training command now requires explicit `--release-test` and a connected, migrated local PostgreSQL database. Development-only `--walk-plan` remains separate and cannot be combined with final-test release. Neither flag activates trading.

Before fitting/evaluating a released final test, the workflow commits a `model_studies` reservation keyed by dataset identity and the physical UTC test interval. It freezes the exact reviewed input-file hash and a model/feature implementation hash. Changing outcomes, feature rows, labels, split definitions, provenance or implementation cannot silently reuse that holdout through this workflow. Concurrent callers serialize through a database advisory lock; a second job sees the reservation and cannot evaluate it again.

Study states are `RESERVED`, `EVALUATED`, and `FAILED`. An identical completed request verifies and returns the existing immutable artifact without retraining. The file hash and stored report must agree. Missing/corrupted artifacts fail closed. A failed evaluation retains its consumed reservation; an interrupted process leaves RESERVED. Neither can be automatically reset or retried. Independent investigation and an audited recovery decision are required; no reset/resume/approval HTTP endpoint exists. These are conservative workflow safeguards, not secrecy controls against a database owner or manually altered Python code.

The workflow records reservation, evaluation and failure audits. Source/implementation changes during evaluation prevent completion. A completed study stores its artifact identity and DRAFT diagnostics. `EVALUATED` means a research calculation was recorded, not that the model is VALIDATED or APPROVED. No `model_versions` approval or live configuration is changed.

`GET /api/research/model-studies/{study_id}/report` provides a read-only status/report with frozen identities and `execution_eligible: false`. The training command returns the study ID for this lookup. No reviewed real-data archive has been supplied, so no genuine development study has been released.

The low-level artifact-writing functions remain available for synthetic tests and controlled library use. The database guard applies to the supported training CLI; those internal functions are not an authorization boundary or a claim that arbitrary external research has never viewed the holdout. Independent final-test review and real-data acceptance remain pending.
