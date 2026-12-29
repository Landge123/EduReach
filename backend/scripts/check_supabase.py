"""Read-only EduReach connectivity check. Never stores the database password."""
import getpass
import socket
import ssl
import sys

from pathlib import Path
import psycopg

CA = str(Path(__file__).resolve().parents[1] / "supabase-ca.crt")

HOST = "aws-0-eu-west-3.pooler.supabase.com"
USER = "postgres.asyxwvoexiembxtfcemm"


def main():
    context = ssl.create_default_context(cafile=CA)
    with socket.create_connection((HOST, 5432), timeout=10) as sock:
        sock.sendall(bytes.fromhex("0000000804d2162f"))  # PostgreSQL SSLRequest
        if sock.recv(1) != b"S":
            raise SystemExit("Pooler did not accept TLS.")
        with context.wrap_socket(sock, server_hostname=HOST) as tls:
            print(HOST, tls.version(), "certificate verified")
    if sys.argv[1:] == ["--tls-only"]:
        return
    if not sys.stdin.isatty():
        raise SystemExit("Run in an interactive terminal.")
    password = getpass.getpass("EduReach Supabase database password: ")
    if not password or password == "[YOUR-DATABASE-PASSWORD]":
        raise SystemExit("Database password required.")
    try:
        with psycopg.connect(host=HOST, port=5432, dbname="postgres", user=USER,
                             password=password, sslmode="verify-full",
                             sslrootcert=CA, connect_timeout=10) as db:
            db.read_only = True
            count, = db.execute(
                "SELECT count(*) FROM pg_catalog.pg_tables WHERE schemaname = 'public'"
            ).fetchone()
            print(f"Connected. Public schema contains {count} tables.")
    except psycopg.Error as exc:
        raise SystemExit(f"Database check failed ({exc.sqlstate or 'connection error'}).") from None


if __name__ == "__main__":
    main()
