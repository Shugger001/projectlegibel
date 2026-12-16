# Research before trade

This is the Legibel-safe reading of the “GitHub repos before you trade” pattern.

## Socratic grill

A five-question grill must be answered before an integrated review can report the gate as passed. The strategy laboratory records answers through `POST /api/research/socratic-gate/reviews`. Passing still cannot dispatch, arm demo execution, or unlock live trading. The form does not offer live, armed, or send modes.

```sh
.venv/bin/python scripts/socratic_gate.py questions
.venv/bin/python scripts/socratic_gate.py record --command-id UUID --answers ANSWERS.json
```

## Wired adapters

`GET /api/research/external-stack` and `scripts/research_stack.py` probe:

| Adapter | Wiring | Cannot do |
| --- | --- | --- |
| OpenBB | Optional `openbb` import | Invent licensed bid/ask or empirical acceptance |
| GS Quant | Optional `gs_quant` import | Unlock live or replace central risk |
| Agent skills | `configs/agent_skills/*/SKILL.md` | Place orders. Optional Jane Street clone belongs under `.local/research/agent_skills` and is not auto-executed |
| Alpaca | Paper account GET only | Submit orders, live mode, demo arming |

```sh
.venv/bin/python scripts/research_stack.py
.venv/bin/python scripts/alpaca_paper_mcp.py
```

Paper Alpaca keys, if used, stay in the environment (`ALPACA_API_KEY`, `ALPACA_SECRET_KEY`, `ALPACA_PAPER_TRADE=true`). `ALPACA_PAPER_TRADE=false` is refused. The MCP tool `alpaca_submit_order` always returns `CHANNEL_NOT_ARMED`. Cursor can load `.cursor/mcp.json` for the paper observer; it still cannot submit orders.

Optional installs (not required for tests):

```sh
.venv/bin/python -m pip install openbb gs-quant
```

## Required grill answers

- Thesis and invalidation must be specific enough to be wrong later.
- Intended stop loss must be stated.
- Calendar/news must be classified as `current`, `stale`, or `missing`.
- Runtime that may send broker orders right now must remain locked (`none`, `live locked`, `not authorized`, `locked`, `no broker orders`, or `not armed`).

## Eight empirical evidence items

`scripts/empirical_readiness.py` and `GET /api/research/empirical-readiness` always keep `empirical_acceptance` false. Owner markers under `.local/research/empirical-evidence/<item>.present` (≤4 KB) become `PRESENT_UNREVIEWED` only. They are not acceptance.

| Item | What to file | How it is validated | Not sufficient |
| --- | --- | --- | --- |
| licensed_bid_ask_history | Tick/candle export you are entitled to store, plus SHA-256 and a rights attestation | Structural import + `rights_confirmed` in the manifest | A ZIP filename or public tick dump |
| historical_contract_specifications | Account-bound specs for the research window: symbol, contract size, tick size/value, volume min/max/step, stops, freeze, margin | Matches the traded account and dates | Current Help Center pages or a create-account screenshot |
| historical_commission_fees_slippage | Broker commission, swap/financing, conversion, and fill-quality notes for that window | Costs used in backtests must cite this file | Constant spread guesses |
| historical_calendar_news | Rights-attested calendar snapshot covering the window, with retrieval time and timezone | Manual import path; layout must be authorized | Scraped Forex Factory JSON |
| historical_account_risk_evidence | Mode, leverage, currency, starting equity, and loss-limit observations for that window | Independent of P&L screenshots | A single-day statement without risk context |
| validated_model_or_explicit_rule_only_scope | Written rule-only scope, or a DRAFT model study that remains unapproved | `GET /api/research/model-studies` lists DRAFT only | A passing software test |
| frozen_out_of_sample_plan | Frozen hashes, embargo, and holdout interval written before looking at results | Protocol files; operator skip is not acceptance | Reusing November 15–20 after skip without a new plan |
| reviewed_holdout_results | Independent review of an accepted holdout, not conditional files | Human review after licensed inputs exist | Conditional replay P&L in leftover TypeScript |

Place files under `.local/research/` using the existing inspectors (`zip-intakes`, `historical-contracts`, `calendar-files`, `holdout-protocols`). Do not paste account passwords. Do not ask this application to scrape a broker login.

`GET /api/research/operator-readiness` lists software, Windows telemetry, market data, licensing, costs, calendar, holdout, reconciliation, empirical acceptance, and the live lock as labels with the next operator action. It is not a percentage complete. `GET /api/research/market-data-quality` restates that mid-price cannot replace bid/ask. `GET /api/research/holdout-plan` keeps November 15–20 skipped and requires a new frozen plan plus licensed inputs.

Optional sidecar `.local/research/empirical-evidence/<item>.intake.json` may record source, coverage interval, rights attestation, and reviewer. `review_state: ACCEPTED` in that file is refused (`SELF_DECLARED_ACCEPTANCE_REFUSED`) and stays unverified. Markers and sidecars never set `empirical_acceptance`.
