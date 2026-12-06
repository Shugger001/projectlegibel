"""Create/start only the project-owned PostgreSQL cluster. No TCP/password exposure."""

import getpass
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOCAL = ROOT / ".local"
DATA = LOCAL / "postgres"
SOCKET = LOCAL / "pgsocket"
MARKER = LOCAL / "legibel-cluster"


def run(*args: str) -> None:
    subprocess.run(args, check=True, cwd=ROOT)


def main() -> None:
    os.umask(0o077)
    LOCAL.mkdir(mode=0o700, exist_ok=True)
    SOCKET.mkdir(mode=0o700, exist_ok=True)
    if sys.argv[1:] == ["stop"]:
        if not MARKER.exists():
            raise SystemExit("Refusing to operate on an unmarked cluster")
        run("pg_ctl", "-D", str(DATA), "stop", "-m", "fast")
        return
    if DATA.exists() and not MARKER.exists():
        raise SystemExit("Existing unmarked data directory; refusing to overwrite")
    if not DATA.exists():
        run(
            "initdb",
            "-D",
            str(DATA),
            "--auth-local=peer",
            "--auth-host=reject",
            "--encoding=UTF8",
            "--locale=C",
        )
        user = getpass.getuser()
        if not user.replace("_", "").isalnum():
            raise SystemExit("Unsupported OS username for peer mapping")
        (DATA / "pg_ident.conf").write_text(
            f"legibel {user} {user}\nlegibel {user} legibel_app\nlegibel {user} legibel_test\n"
        )
        (DATA / "pg_hba.conf").write_text("local all all peer map=legibel\n")
        with (DATA / "postgresql.conf").open("a") as config:
            config.write(
                f"\nlisten_addresses = ''\nunix_socket_directories = '{SOCKET}'\nport = 55432\n"
            )
        MARKER.write_text("Project Legibel local development cluster\n")
    status = subprocess.run(["pg_ctl", "-D", str(DATA), "status"], capture_output=True)
    if status.returncode:
        run("pg_ctl", "-D", str(DATA), "-l", str(LOCAL / "postgres.log"), "start", "-w")
    import psycopg
    from psycopg import sql

    with psycopg.connect(host=str(SOCKET), port=55432, dbname="postgres", autocommit=True) as conn:
        for role, database in [("legibel_app", "legibel_dev"), ("legibel_test", "legibel_test")]:
            if not conn.execute("SELECT 1 FROM pg_roles WHERE rolname=%s", (role,)).fetchone():
                conn.execute(
                    sql.SQL("CREATE ROLE {} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE").format(
                        sql.Identifier(role)
                    )
                )
            if not conn.execute(
                "SELECT 1 FROM pg_database WHERE datname=%s", (database,)
            ).fetchone():
                conn.execute(
                    sql.SQL("CREATE DATABASE {} OWNER {}").format(
                        sql.Identifier(database), sql.Identifier(role)
                    )
                )
    env = ROOT / ".env"
    if not env.exists():
        env.write_text(
            f"DATABASE_URL=postgresql+psycopg://legibel_app@/legibel_dev?host={SOCKET}&port=55432\nTRADING_MODE=LIVE_LOCKED\n"
        )
    test_env = LOCAL / "test.env"
    test_env.write_text(
        f"TEST_DATABASE_URL=postgresql+psycopg://legibel_test@/legibel_test?host={SOCKET}&port=55432\n"
    )
    print("Project database ready. Existing .env preserved; test connection in .local/test.env.")


if __name__ == "__main__":
    main()
