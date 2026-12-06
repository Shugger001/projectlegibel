# Phase 0 feasibility — 2026-11-03

## Observed environment

Read-only checks found an empty Git repository on branch `main`, without commits, source code, package manifests, or workspace AGENTS.md instructions. Standard system and user application directories were inspected; this is not an exhaustive search for VM images elsewhere.

- macOS 27.0, build 26A428; ARM64.
- Python 3.13.9 and pip 25.2.
- Node.js 24.14.0 and npm 11.9.0.
- Git 2.50.1; Homebrew available.
- PostgreSQL 16.15 client and server binaries available. `pg_isready` reported no response at `/tmp:5432`; no database was created or started. Other endpoints were not checked.
- `uv`, Docker, and `prlctl` absent from PATH. Parallels, VMware Fusion, and UTM were not found in the standard application listings. Cursor and Xcode were present.
- `df -h .` reported a 460 GiB volume with **12 GiB available**, 98% utilization. Free space must be reviewed before dependency downloads or a Windows VM installation. VM capacity and installation headroom have not been established.
- RAM inspection via `sysctl` was denied by the execution sandbox. Physical memory remains unverified.

No secrets, account identifiers, remote URLs, or sensitive environment variables were read. No broker authentication or execution was attempted.

## Feasibility conclusion

The installed development tools are sufficient to begin an isolated Python/React foundation, subject to dependency resolution and disk capacity checks. PostgreSQL installation exists but application database availability is not verified. Docker is optional and will not be required for the initial foundation.

Windows broker integration is **conditionally feasible, not verified**. Parallels documents Windows 11 ARM support on Apple Silicon and execution of many x86/x64 applications through Windows emulation. That does not establish compatibility of the combined MT5 terminal, native Python extension, and terminal IPC.

The MetaTrader5 PyPI release inspected publishes Windows x86-64 wheels, including a CPython 3.13 wheel. There was no macOS ARM or Windows ARM-native wheel in that release's file listing. The proposed compatibility experiment therefore uses Windows x64 CPython under emulation, rather than assuming ARM Python can load an x64 extension. This is a hypothesis requiring an actual VM test.

Before bridge implementation, record Windows version and architecture, x64 Python version, MT5 terminal build, package version, and virtualization version. Verify import, initialization, terminal/account identity, demo account classification, symbol specifications, current bid/ask, history, positions, and read-only reconciliation. Run no orders during this feasibility test. If it fails, stop broker integration and evaluate a supported x64 Windows host with the user; do not silently substitute Wine or an unofficial API.

No virtualization product or paid license has been selected or purchased. Local VM setup requires sufficient disk space, memory verification, a supported virtualization choice, Windows licensing as applicable, and user-provided demo-account setup inside Windows.

## External data and access

The supplied Forex Factory calendar URL was inspected. Its Weekly Export section offers ICS, CSV, JSON, and XML. The notices page reserves rights over calendar content and its database. A public export link alone does not establish permission for continuous ingestion, storage, or redistribution. Permitted automated use, refresh limits, and coverage/release-state semantics remain unresolved.

Initial implementation choice: a provider interface and explicit manual import of data the user is entitled to use, preserving source, retrieval time, coverage interval, timezone, revisions, and validation status. No scraper, undocumented endpoint, or automated download is authorized by this report. Manual imports must also respect the source's terms. Unverified release status, expired coverage, stale retrieval, or malformed imports block new entries. A weekly export must not be assumed to provide real-time actual releases.

Historical bid/ask data with known provenance and permitted research use is also required. No dataset was supplied or downloaded. Strategy performance and model feasibility cannot be measured until suitable data exists.

## Blockers and phase boundaries

1. Low available disk space: assess capacity before installations, especially Windows.
2. Windows VM and MT5/x64 Python combination: not installed or tested; blocks verified broker integration, not isolated backend work.
3. Exness demo account/server and terminal access: unavailable/unverified. Credentials must remain inside Windows, never in chat or source control.
4. Forex Factory automation permission and freshness/release coverage: unresolved; safe imports and entry blocking are the fallback.
5. Historical data and experiment evidence: absent; no strategy or ML performance claims are possible.
6. Database instance: not responding at checked default socket; provision an isolated local development cluster during Phase 1.

Phase 0 contains documentation only. Phase 1 should implement configuration, health checks, persistence/migrations, logging, tests, and a minimal frontend-to-API connection. Execution remains absent. The later risk defaults remain 1% intended per-trade risk and a 3% daily loss limit; these are configuration requirements, not tested loss guarantees.

## Sources inspected

- [MetaQuotes Python integration](https://www.mql5.com/en/docs/python_metatrader5): documented terminal, account, market-data and execution functions.
- [MetaTrader5 distribution files](https://pypi.org/project/MetaTrader5/#files): Windows x86-64 wheel availability.
- [Parallels Windows ARM documentation](https://www.parallels.com/products/desktop/microsoft-authorized-solution-windows-11-arm/): virtualization and emulation capabilities, not MT5 certification.
- [Forex Factory calendar](https://calendar.forexfactory.com/calendar): official export links.
- [Forex Factory notices](https://www.forexfactory.com/notices): content/database restrictions; no automated access permission established.

Documentation checks are not installed-system compatibility tests. Recheck changing vendor requirements before installation.
