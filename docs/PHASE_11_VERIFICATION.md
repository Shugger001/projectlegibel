# Phase 11 live-readiness assessment

The live-readiness reporter is implemented. It always returns `LIVE_LOCKED` with `live_unlocked` false. It does not enable live trading.

The 7 December 2026 follow-up recorded an operator skip of the November 15–20 tick archives. Live-readiness no longer lists those ZIPs as an incomplete-file defect. `GET /api/research/holdout-archives` reports `OPERATOR_SKIPPED`. The skip is not an accepted holdout. Empirical acceptance remains blocked. The command channel stays unarmed. Reconciliation remains unverified.

Software verification covers intent persistence, locked dispatch, command authentication/replay rejection, illegal lifecycle edges, and ambiguous-outcome freeze. Those tests do not constitute demo performance, out-of-sample profitability, or security clearance for production networking.

Broker and calendar observation producers are implemented. They report `CURRENT` only from a fresh Windows inventory journal or a rights-attested manual snapshot that is still inside its age window. CLI flags cannot mark evidence current. Current observation is not a live feed, licensed calendar source, or dispatch permission. `GET /api/research/observation-producers` reports Tailscale ingest as `TELEMETRY_ONLY` with `write` `NOT_ATTEMPTED`.

A five-question socratic research grill is implemented in the API, CLI, and strategy laboratory. Passing it does not arm demo dispatch or unlock live trading. The laboratory form does not offer live, armed, or send modes.

OpenBB and GS Quant are probed if installed. Local agent skills live in `configs/agent_skills`. Alpaca is wired as paper observation plus an MCP that refuses every order. Live Alpaca mode is refused. None of these adapters are empirical acceptance or dispatch permission. `GET /api/research/external-stack` is shown on the strategy laboratory and settings. Adapters cannot dispatch.

The empirical-acceptance checklist is exposed on the strategy laboratory and as `GET /api/research/empirical-readiness`. Missing licensed items stay missing. Owner `.present` markers, if any, remain `PRESENT_UNREVIEWED` and cannot set `empirical_acceptance`. Acquisition plans for the eight canonical identifiers are attached; they do not create a second evidence system.

Sprint 13 adds read-only `GET /api/research/observation-preflight`, `observation-session`, `operator-readiness`, `market-data-quality`, and `holdout-plan`. Preflight does not start the Windows sender. A session report is journal-backed and is not current unless telemetry is `FRESH_OBSERVATION` and inventory is `EVIDENCE_AVAILABLE` inside their freshness windows. Operator readiness uses explicit labels, not fake percentages. Mid-price substitution remains forbidden. The November 15–20 skip remains `OPERATOR_SKIPPED` and cannot become an accepted holdout.

`GET /api/research/broker-exports` inspects stored authenticated raw history ZIPs. Review is not import, licensed rights, or a backtest.

`GET /api/research/tick-diagnostics` reads stored tick diagnostic sidecars. It does not restage ZIPs, certify sessions, or accept a backtest.

`GET /api/research/zip-intakes` inspects ZIP intake sidecars. Rights stay unrecorded. Archives are not restaged.

`GET /api/research/research-summaries` inspects stored paired M5/M15 metadata and coverage sidecars. Candle arrays are not returned. Empty-interval omission is not session completeness.

`GET /api/research/evidence-needed` reads stored historical contract/cost/session gap records. Null fields stay missing. Current help pages are not historical proof.

`GET /api/research/holdout-protocols` inspects frozen November M5 protocol files only. Result trade lists and P&L are not loaded. A protocol is not an accepted holdout.

`GET /api/research/session-selection` inspects stored jointly-complete session counts. Bucket presence is not tick coverage or a backtest.

`GET /api/research/replay-preflight` inspects stored M5 preflight sidecars. Missing availability and off-grid tails do not grant rounding, a live feed, or a backtest.

`GET /api/research/quote-audits` inspects stored entry, exit and fill-simulation sidecars. Conditional quote counts are not broker orders or verified fills. P&L is not returned.

`GET /api/research/conditional-replays` inspects stored conditional technical-replay files. Session decisions and P&L are not returned. Executed orders remain zero.

`GET /api/research/replay-scripts` inspects stored November holdout replay scripts. The scripts are not executed. Source text is not returned.

The overview Backtest Results card no longer displays hardcoded November simulated P&L. Those windows remain not accepted.

`GET /api/research/broker-notes` inspects current screenshots and support transcriptions. Displayed commission, swap and tick values are not copied as historical costs.

`GET /api/research/vendor-imports` inspects stored vendor holdout-import files. Narrative P&L and trade lists are not returned. Actual fills remain unverified.

`GET /api/research/holdout-results` inspects stored November M5 holdout-result files. P&L, trade lists and outcome tables are not returned. Actual fills remain unverified.

`GET /api/research/historical-contracts` inspects owner-filed statements and create-account screenshots. Specs stay unconfirmed. Statement P&L is not returned.

`GET /api/research/model-studies` lists reserved, evaluated, and failed offline studies without report bodies or P&L. Evaluated remains DRAFT. Inference stays blocked. The leftover November replay TypeScript module was removed so overview cannot display hardcoded P&L.

GitHub Actions workflow `.github/workflows/software.yml` is split into independent jobs: tracked-secret scan, Python lint, unit tests, PostgreSQL integration tests, and frontend checks. A unit-test failure no longer skips the dashboard job.

The 16 December 2026 run `49701376214` failed because `tests/unit/test_market_data.py` spawned `.venv/bin/python`, which does not exist on GitHub-hosted runners. CLI tests now use the active interpreter (`sys.executable`). That run is not a later green Actions result.

### Completion tracks (software vs evidence)

- Research software: implemented and locally verifiable with `scripts/verify.py`. Live remains locked.
- Empirical/strategy validation: BLOCKED until the eight licensed items are reviewed. Operator skip of November 15–20 is not an accepted holdout.
- Demo observation: software complete; last Windows telemetry was stale as of late November 2026 until the operator restarts the Tailscale sender.
- Live trading readiness: 0%. `LIVE_LOCKED`. No auto-enable path.

Outstanding: licensed historical evidence, an authorized live calendar feed, an armed demo dispatch procedure under explicit operator control, recovery drills against a live Windows terminal, and a reviewed live-authorization process. None of those are implied by this phase’s software.
