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
