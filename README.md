# Project Legibel

Risk-controlled forex research and execution platform for macOS with a separate read-only Windows MT5 demo bridge.

**Research workflows, read-only Exness demo telemetry, a standalone MT5 demo execution test, integrated fill review, and a locked execution framework are implemented. The framework records intents, refuses dispatch, observes whether broker inventory and stored calendar snapshots are currently fresh, and requires a socratic research grill that still cannot place orders. OpenBB, GS Quant, local agent skills and paper Alpaca observation are wired as research adapters; Alpaca orders stay refused. Offline model studies are listed as DRAFT only. Live trading remains locked.**

## Run locally

For configured installations, use `Start-Legibel.command` or `.venv/bin/python scripts/legibel.py start`. See [local service recovery](docs/LOCAL_SERVICE_RECOVERY.md) for status, shutdown and bounded restarts.

For manual setup, follow [development setup](docs/DEVELOPMENT_SETUP.md) for installation, isolated PostgreSQL setup, tests, launch and shutdown commands. Once dependencies and database are set up, run these in separate terminals:

```sh
.venv/bin/python -m uvicorn apps.api.main:create_app --factory --host 127.0.0.1 --port 8000 --no-access-log
```

```sh
npm --prefix apps/dashboard run dev -- --host 127.0.0.1 --port 5173 --strictPort
```

Open http://127.0.0.1:5173/ for eight dashboard pages backed by read-only PostgreSQL APIs. The private demo bridge can supply verified observations; stale or missing sources remain unavailable. Calendar imports and genuine research datasets are still required.

## Documentation

- [Phase 11 live-readiness assessment](docs/PHASE_11_VERIFICATION.md)
- [Research before trade](docs/RESEARCH_BEFORE_TRADE.md)
- [Execution framework](docs/EXECUTION_FRAMEWORK.md)
- [Phase 10 integrated demo verification](docs/PHASE_10_VERIFICATION.md)

- [Phase 9 Windows MT5 read-only bridge foundation](docs/MT5_EXNESS_SETUP.md)

- [Phase 8 calendar provider and news policy](docs/NEWS_INTELLIGENCE.md)

- [Phase 7 offline model research and remaining acceptance](docs/MACHINE_LEARNING.md)

- [Backtesting, chronological plans and empirical acceptance](docs/BACKTESTING.md)
- [Phase 6 implementation and verification](docs/PHASE_6_VERIFICATION.md)

- [Risk policy, sizing and emergency stop](docs/RISK_MANAGEMENT.md)
- [Phase 5 implementation and verification](docs/PHASE_5_VERIFICATION.md)

- [Baseline rules and research commands](docs/STRATEGY_DESIGN.md)
- [Phase 4 evidence and pending evaluation](docs/PHASE_4_VERIFICATION.md)

- [Historical import format and commands](docs/MARKET_DATA.md)
- [Phase 3 evidence and limits](docs/PHASE_3_VERIFICATION.md)

- [Phase 2 implementation, evidence and limits](docs/PHASE_2_VERIFICATION.md)
- [Domain storage contracts](docs/DATA_MODELS.md)

- [Phase 1 implementation, evidence and limits](docs/PHASE_1_VERIFICATION.md)
- [Development setup](docs/DEVELOPMENT_SETUP.md)
- [Troubleshooting](docs/TROUBLESHOOTING.md)
- [Original requirements](docs/MASTER_SPECIFICATION.txt)
- [Phase 0 feasibility report](docs/FEASIBILITY.md)
- [Architecture and delivery gates](docs/ARCHITECTURE.md)

The existing VoiceStudio directory is the monorepo root. October and November tick research has produced conditional replay results. Historical risk, news, contract and model evidence is still needed for empirical acceptance; `.venv/bin/python scripts/empirical_readiness.py` reports that checklist without inventing results. The Windows/Exness demo connection and private telemetry have been verified. Reconciliation remains UNVERIFIED. November 15–20 tick archives were skipped by operator instruction; `.venv/bin/python scripts/holdout_archives.py` reports `OPERATOR_SKIPPED`, not an accepted holdout.
