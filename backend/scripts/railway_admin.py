"""Create the first EduReach administrator with an interactive, local password prompt."""
import os
from pathlib import Path
import sys

from sqlalchemy.engine import make_url
from scripts.check_supabase import HOST, USER, CA
from scripts.connect_railway import PROJECT


def main():
    if os.getenv("RAILWAY_PROJECT_ID") != PROJECT or os.getenv("RAILWAY_SERVICE_NAME") != "api":
        raise SystemExit("Run through railway run --service api in the EduReach project.")
    url = make_url(os.environ["DATABASE_URL"])
    if (url.host, url.username, url.database) != (HOST, USER, "postgres"):
        raise SystemExit("Unexpected Supabase project")
    os.environ["DATABASE_URL"] = url.update_query_dict({
        "sslrootcert": Path(CA).as_posix(), "sslmode": "verify-full"
    }).render_as_string(hide_password=False)
    from app.core.database import SessionLocal
    from sqlalchemy import text
    from scripts.create_admin import main as create_admin

    with SessionLocal() as db:
        if db.scalar(text("SELECT EXISTS (SELECT 1 FROM public.users WHERE role='admin')")):
            print("An administrator already exists.")
            return
    if sys.argv[1:] == ["--check"]:
        print("Ready for first administrator.")
        return
    if sys.argv[1:] or not sys.stdin.isatty():
        raise SystemExit("Run interactively with no arguments")
    create_admin()


if __name__ == "__main__":
    main()
