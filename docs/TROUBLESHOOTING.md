# Troubleshooting

- **API fails configuration validation:** run from the repository root; `.env` must have a valid `postgresql+psycopg` URL. Run the database setup first. A copied placeholder template is not a configured connection. LIVE_ENABLED is intentionally unsupported.
- **Readiness returns 503:** start the project database and run `.venv/bin/alembic upgrade head`. Check `.local/postgres.log` locally. A healthy process can have an unavailable database.
- **Peer authentication fails:** use the macOS account that initialized this project cluster. The peer map is intentionally restricted to that account.
- **Database setup refuses an existing directory:** do not delete or repurpose it. Inspect ownership and backups before any recovery; setup deliberately refuses to overwrite unmarked clusters.
- **Sandbox denies PostgreSQL shared memory, sockets, or local servers:** the Codex execution environment requires approval for those operations. The application itself does not need administrator/root privileges.
- **Dashboard cannot reach backend:** start the API at 127.0.0.1:8000, then use Check connections. Restart Vite if its proxy configuration changed.
- **5173 or 8000 already in use:** identify the owning process; stop only this project's terminal session. Do not kill unrelated applications. Changing the API port also requires updating the Vite proxy.
- **Bridge/calendar unavailable:** expected in Phase 1. There is no integration yet, and no configuration should misrepresent one as connected.
- **Low disk space:** stop services and review disk capacity before dependency/VM downloads; do not delete the database as a cleanup shortcut.

- **Dashboard says records could not be loaded:** the view request failed; this is distinct from a successful empty collection. Apply the latest migration, restart the API and refresh. Check `/api/views/overview` through Vite; both `/api` and `/health` need the development proxy.
- **Mode says unverified:** the current readiness response was not received or did not match the expected schema. The dashboard never uses a stale success response as proof that trading can run.

- **Historical import rejected:** inspect the report codes/CSV row numbers; do not sort, fill or remove problematic observations silently. Fix the source/export metadata or justify a new versioned research policy.
- **Historical read returns 409:** a quarantined dataset or missing/corrupted archive cannot be used. Inspect its report and restore exact hashed artifacts if lost. Never relabel a rejected source as accepted manually.
- **No observations before a decision time:** this may be correct. Completed candles and source availability are gated independently; export-time availability cannot be backdated.

- **Strategy replay is blocked:** check that the paired-candle dataset is accepted, archived artifacts are intact, exact symbols/timeframes match, and aware decision bounds fit the dataset. A future export-time availability barrier is not a reason to backdate inputs.
- **STRATEGY_VERSION_CONTENT_MISMATCH:** registered code/configuration evidence changed under the same code version. Review the change and create a new version; do not overwrite the stored draft.
- **Replay shows candidates but no win rate:** expected. Technical candidates are unexecuted proposals; financial backtests require later risk/news/cost validation and real data.

- **Emergency stop engaged after upgrade:** expected INITIAL_SAFETY_LOCK. No Phase 5 resume command exists; verified recovery and execution integration must be implemented first. Never clear the database flag to force trading.
- **Loss baseline or historical peak missing:** the risk engine will not infer opening equity from the current account value. Supply authenticated source evidence through the future trusted adapter; no manual reset endpoint exists.
- **Duplicate or pending reservation blocks entry:** expiry/restart do not prove an order failed. Verified reconciliation is required before capacity can be released; do not remove reservation rows manually.
- **Risk persistence fails:** no approval may be used. Read `/api/risk/status`; restore the database and apply migrations before attempting any further risk operation.
