# Sprint 13 progress register

This file is for the next Cursor session. It is not empirical acceptance.

## Completed (software)

- Read-only Mac observation preflight and journal-backed session report.
- Windows sender preflight module (`windows.mt5_execution_bridge.preflight`); does not start `send.py`.
- Operator readiness GET/CLI/laboratory panel (labels A–J, no fake percentages).
- Eight-item acquisition plans on the existing empirical intake path.
- Market-data quality report wrapping tick diagnostics; mid-price substitution forbidden.
- Future holdout-plan inspector; November 15–20 remains operator-skipped.
- Closed-trade evaluation metrics (Sharpe/Sortino/averages/exposure/frequency/loss streak) without claiming broker results.
- Extra reconciliation finding labels; status stays UNVERIFIED.
- CI-equivalent endpoints locked: no sender start, no live unlock, no self-declared acceptance.

## In progress / not claimed

- Actual Windows telemetry: **not current** unless journals show `FRESH_OBSERVATION` + `EVIDENCE_AVAILABLE`.
- Empirical validation: still BLOCKED.

## Blocked by operator

- Start the Windows observation sender locally with the private profile and pairing (explicit authorization required; this sprint does not start it remotely).
- File licensed bid/ask, historical specs, costs, calendar rights, and account-risk evidence.
- Write a new frozen holdout plan (do not reuse skipped November 15–20 as accepted).
- Independent holdout review after licensed inputs exist.

## Blocked by external data / licensing

- Licensed historical bid/ask for the research window.
- Redistribution rights for any calendar dump.
- Historical contract and cost records (current Help Center is not history).

## Requires independent review

- All eight empirical items.
- Any future holdout result.
- Reconciliation cannot be approved from a standalone demo round-trip.

## Do not repeat

- Do not rebuild the FastAPI/dashboard foundation.
- Do not start `send.py` without operator authorization on a genuine Windows host.
- Do not change git config or GitHub authentication.
- Keep `LIVE_LOCKED`. No demo dispatch arming.
