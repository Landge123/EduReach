"""One-time bootstrap for the empty EduReach Supabase database."""
import getpass
import io
from pathlib import Path
import sys

import psycopg
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from scripts.check_supabase import CA, HOST, USER


def plan():
    output = io.StringIO()
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"),
                    output_buffer=output)
    head = ScriptDirectory.from_config(config).get_current_head()
    command.upgrade(config, "head", sql=True)
    from app.core.database import Base
    sql = output.getvalue().strip()
    if not sql.startswith("BEGIN;") or not sql.endswith("COMMIT;"):
        raise RuntimeError("Expected transactional migration SQL")
    body = sql[6:-7]
    if any(token in body.upper() for token in ("COMMIT;", "ROLLBACK;", "BEGIN;")):
        raise RuntimeError("Unexpected transaction boundary")
    return body, head, set(Base.metadata.tables) | {"alembic_version"}


def initialize(db, body, head, expected):
    db.execute("SET LOCAL search_path = public")
    db.execute("SET LOCAL lock_timeout = '5s'")
    db.execute("SELECT pg_advisory_xact_lock(728461203)")
    tables = "SELECT tablename, rowsecurity FROM pg_tables WHERE schemaname = 'public'"
    if db.execute(tables).fetchone():
        raise SystemExit("Stopped. Public schema already contains tables.")
    db.execute(body)
    if set(dict(db.execute(tables))) != expected:
        raise RuntimeError("Unexpected table set")
    for name in sorted(expected):
        table = psycopg.sql.Identifier("public", name)
        for statement in ("ALTER TABLE {} ENABLE ROW LEVEL SECURITY",
                          "REVOKE ALL ON TABLE {} FROM PUBLIC, anon, authenticated"):
            db.execute(psycopg.sql.SQL(statement).format(table))
    if dict(db.execute(tables)) != dict.fromkeys(expected, True):
        raise RuntimeError("Row security verification failed")
    if db.execute("SELECT version_num FROM alembic_version").fetchall() != [(head,)]:
        raise RuntimeError("Migration revision mismatch")


def main():
    migration = plan()
    print(f"EduReach {USER} at {HOST}: {len(migration[2])} tables, revision {migration[1]}")
    if sys.argv[1:] == ["--preview"]:
        return
    if sys.argv[1:] != ["--apply"] or not sys.stdin.isatty():
        raise SystemExit("Use --preview or run --apply in an interactive terminal.")
    password = getpass.getpass("EduReach database password: ")
    if not password:
        raise SystemExit("Password required")
    with psycopg.connect(host=HOST, port=5432, user=USER, dbname="postgres",
                         password=password, sslrootcert=CA, sslmode="verify-full",
                         connect_timeout=10) as db:
        initialize(db, *migration)
    print("Migration committed. Tables, row security and revision verified.")


if __name__ == "__main__":
    main()
