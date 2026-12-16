# Development setup — Phases 1–5

Verified on this ARM64 Mac with Python 3.13.9, Node 24.14.0 and PostgreSQL 16.15. Run from the repository root. The Python and frontend lock files pin the installed dependency graphs. Check available disk space before installation.

## First installation

```sh
cd /Users/shugger_dadie/Downloads/VoiceStudio
df -h .
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.lock
npm --prefix apps/dashboard ci
.venv/bin/python scripts/database.py
.venv/bin/python -m alembic upgrade head
.venv/bin/python scripts/verify.py
```

The database script uses installed PostgreSQL binaries from PATH. It creates `.local/postgres` and an owner-only socket directory, starts only its marked cluster, and creates separate non-superuser roles/databases `legibel_app`/`legibel_dev` and `legibel_test`/`legibel_test`. Existing unmarked data directories are refused. Existing `.env` is preserved. On initial setup it writes a valid `.env` and `.local/test.env`, with no password needed.

Unlike the Phase 0 proposal, this development database has **no TCP listener**. Peer authentication maps the current macOS user to the project roles over an owner-only Unix socket. Port 55432 names the socket, not a listening network port. The local OS user is trusted; this is not production or multi-user authentication. Broker credentials are neither requested nor stored.

Do not copy `.env.example` over the generated `.env`: its database URL is deliberately a placeholder. If you already copied the template, remove or replace only its placeholder DATABASE_URL with the local socket connection described in `scripts/database.py`. Keep `.local/` and `.env` private and out of Git. A moved checkout needs a new socket path/configuration; do not move a running database directory.

## Launch

Start the database if stopped:

```sh
.venv/bin/python scripts/database.py
```

Run the API in one terminal:

```sh
.venv/bin/python -m uvicorn apps.api.main:create_app --factory --host 127.0.0.1 --port 8000 --no-access-log
```

Run the dashboard in a second terminal:

```sh
npm --prefix apps/dashboard run dev -- --host 127.0.0.1 --port 5173 --strictPort
```

Open http://127.0.0.1:5173/. Vite proxies `/health` and `/api` to the API at port 8000; the browser makes same-origin requests. This proxy is development-only. The production build is verified as an artifact but production hosting is not configured.

```sh
curl --fail http://127.0.0.1:8000/health/live
curl --fail http://127.0.0.1:8000/health/ready
```

Liveness proves process availability. Readiness checks the current foundation migration in PostgreSQL with bounded connection/query/pool waits. HTTP 200 means API/database foundation readiness; it does **not** mean trading readiness. `trading_eligible` is always false. Missing bridge/calendar are explicit restrictions. HTTP 503 indicates database or migration unavailability.

## Checks and shutdown

```sh
.venv/bin/python scripts/verify.py
```

The verifier requires the test database configuration and runs real PostgreSQL migration, persistence and API tests, Python lint/format/type checks, dependency consistency checks, frontend boundary tests, formatting/type checks and a production build. Direct `pytest` skips the PostgreSQL test if TEST_DATABASE_URL is absent; use the verifier for full acceptance. Tests only write into the named test database.

Stop API and Vite using Ctrl-C in their terminals, then stop only this project database:

```sh
.venv/bin/python scripts/database.py stop
```

No tests submit broker orders. Read-only dashboard endpoints expose persisted collections and public configuration. No order-submission, configuration-edit, mode-unlock, or account-login endpoints exist.

## Dependency maintenance

Direct Python dependencies are pinned in `pyproject.toml`; the complete tested environment is recorded in `requirements.lock`. Resolve intentional changes in a clean Python 3.13 virtual environment, regenerate the lock, run the verifier, and review the diff. Frontend packages use exact versions and package-lock.json. Do not run unreviewed upgrades during trading.

## After a schema update

Stop the API terminal, run `.venv/bin/python -m alembic upgrade head`, then restart the API using the factory command above. The current risk implementation requires revision `0005_risk`; an older schema intentionally fails readiness and data reads. Never run migration downgrade commands against development or future real trading data to test rollback; migration rollback tests use only the isolated test database.

## Historical data

See [market-data guide](MARKET_DATA.md) for local CSV/manifest validation, import and point-in-time query commands. No automatic download or source licensing is assumed. The source archive and database must be backed up together. `scripts/verify.py` now checks the services package as well as API/shared code.

## Baseline research

See [strategy design](STRATEGY_DESIGN.md) for DRAFT registration and technical-replay commands. Registration does not activate trading. No live or demo order endpoint exists; research candidates are explicitly BACKTEST-origin and cannot execute.

## Independent risk and emergency stop

See [risk management](RISK_MANAGEMENT.md) for evidence contracts, daily/drawdown latches and the audited local `scripts/risk_control.py engage --reason "..."` command. Safety initializes engaged. No browser mutation, risk-approval HTTP endpoint, automated resume or close-position operation exists.
