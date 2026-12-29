"""Validate the EduReach database and set its Railway variable over stdin."""
from getpass import getpass
from pathlib import Path
import shutil
import subprocess
import sys
from urllib.parse import quote

import psycopg
from alembic.config import Config
from alembic.script import ScriptDirectory
from scripts.check_supabase import HOST, USER, CA

PROJECT = "498ea0ee-3146-4f9c-a518-f38f6a7e3ce4"
API = "2993111e-b12d-426d-bdee-e47d8c732cc7"


def main():
    if not sys.stdin.isatty():
        raise SystemExit("Run in an interactive terminal")
    password = getpass("Supabase database password for EduReach on Railway: ")
    if not password:
        raise SystemExit("No password entered")
    cfg = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    head = ScriptDirectory.from_config(cfg).get_current_head()
    with psycopg.connect(host=HOST, user=USER, password=password, port=5432,
                         dbname="postgres", sslmode="verify-full", sslrootcert=CA,
                         connect_timeout=10) as db:
        db.read_only = True
        if db.execute("SELECT version_num FROM public.alembic_version").fetchall() != [(head,)]:
            raise SystemExit("Unexpected migration version")
    url = (f"postgresql+psycopg://{USER}:{quote(password, safe='')}@{HOST}:5432/"
           "postgres?sslmode=verify-full&sslrootcert=/app/supabase-ca.crt")
    cli = shutil.which("npx.cmd") or shutil.which("npx")
    if not cli:
        raise SystemExit("npx required")
    subprocess.run([cli, "--offline", "--yes", "@railway/cli", "variable", "set",
                    "--project", PROJECT, "--environment", "production", "--service", API,
                    "--skip-deploys", "--stdin", "DATABASE_URL"], input=url.encode(),
                   stdout=subprocess.DEVNULL, check=True)
    print("Database revision verified and URL saved to Railway.")


if __name__ == "__main__":
    main()
