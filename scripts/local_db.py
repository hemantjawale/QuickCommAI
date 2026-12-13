"""Start a private PostgreSQL cluster on Windows for this demo only."""

import os
from pathlib import Path
import secrets
import subprocess

ROOT = Path(__file__).resolve().parents[1] / ".local"
BIN = ROOT / "pg" / "Library" / "bin"
DATA = ROOT / "pgdata"
URL = ROOT / "database.url"


def start_database():
    if os.getenv("DATABASE_URL"):
        return  # A developer who already has pgvector can supply a connection.
    if not (BIN / "initdb.exe").exists():
        raise SystemExit("Follow the PostgreSQL setup in README.md first.")

    env = os.environ.copy()
    env["PATH"] = f"{BIN};{ROOT / 'pg'};{env['PATH']}"

    def run(program, *args, **kwargs):
        return subprocess.run([BIN / (program + ".exe"), *args], env=env, **kwargs)

    if not (DATA / "PG_VERSION").exists():
        # Generate one random password. Both the data and URL are ignored by Git.
        password = secrets.token_urlsafe(32)
        URL.write_text(f"postgresql://quickcomm:{password}@127.0.0.1:55432/postgres")
        temporary = ROOT / "init-password"
        temporary.write_text(password)
        try:
            run("initdb", "-D", DATA, "-U", "quickcomm", "-A", "scram-sha-256",
                "-E", "UTF8", "--locale=C", f"--pwfile={temporary}", check=True)
        finally:
            temporary.unlink()

    if run("pg_ctl", "status", "-D", DATA, capture_output=True).returncode:
        run("pg_ctl", "start", "-D", DATA, "-l", ROOT / "postgres.log",
            "-o", "-p 55432 -h 127.0.0.1", "-w", check=True)


if __name__ == "__main__":
    start_database()
