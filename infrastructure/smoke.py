"""Build a disposable production stack with dummy secrets and a loopback HTTP edge."""
import os
import argparse
from pathlib import Path
import secrets
import subprocess
import tempfile
import urllib.request
import urllib.error

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--load", action="store_true")
    args = parser.parse_args()
    project = "edureach-smoke-" + secrets.token_hex(5)
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp)
        envfile = path / "smoke.env"
        envfile.write_text("JWT_SECRET_KEY=" + secrets.token_hex(48) +
                           "\nMSG91_CREDENTIALS_ENCRYPTION_KEY=" + secrets.token_urlsafe(32) + "=\n")
        overlay = path / "smoke.yml"
        overlay.write_text("""services:
  web:
    environment:
      SITE_ADDRESS: ":80"
    ports: !override
      - "127.0.0.1::80"
  backup:
    volumes: !override
      - testcopies:/backups
      - uploads_data:/uploads:ro
      - ./backup.sh:/backup.sh:ro
volumes:
  testcopies:
""")
        env = dict(os.environ, DOMAIN="test.invalid", POSTGRES_PASSWORD=secrets.token_hex(32),
                   APP_ENV_FILE=envfile.as_posix(), POSTGRES_DB="smoke", POSTGRES_USER="smoker")
        base = ["docker", "compose", "-p", project, "--env-file", str(envfile),
                "-f", "infrastructure/docker-compose.yml", "-f", "infrastructure/compose.production.yml",
                "-f", str(overlay), "--profile", "backups"]

        def run(*args, capture=False):
            return subprocess.run(base + list(args), cwd=ROOT, env=env, check=True,
                                  stdout=subprocess.PIPE if capture else None, text=True).stdout

        try:
            run("up", "-d", "--build", "--wait", "--wait-timeout", "260", "--scale", "worker=2")
            address = run("port", "web", "80", capture=True).strip()
            for route, status in [("/", 200), ("/campaigns", 200), ("/health/ready", 200),
                                  ("/api/v1/campaigns/", 401)]:
                request = urllib.request.Request("http://" + address + route, headers={"Host": "test.invalid"})
                try:
                    with urllib.request.urlopen(request, timeout=10) as response:
                        code = response.status
                        if route == "/":
                            assert b'id="root"' in response.read()
                except urllib.error.HTTPError as error:
                    code = error.code
                assert code == status, (route, code)
            run("exec", "-T", "backup", "sh", "-ec",
                "pg_restore -l /backups/*.dump >/dev/null && tar -tzf /backups/*.tar.gz >/dev/null")
            run("exec", "-T", "api", "python", "-c",
                "from app.workers.tasks import health_check; assert health_check.delay().get(timeout=20)['status']=='ok'")
            # Prove recovery with known data using the same backup entrypoint.
            run("exec", "-T", "postgres", "psql", "-U", "smoker", "-d", "smoke", "-v", "ON_ERROR_STOP=1",
                "-c", "CREATE TABLE restore_probe AS SELECT 42 AS value")
            run("exec", "-T", "api", "sh", "-ec", "echo restored >/app/storage/uploads/probe")
            run("exec", "-T", "backup", "sh", "-ec", """
                sh /backup.sh once
                createdb restore_check
                base=$(ls -1t /backups/*.ok | head -1)
                base=${base%.ok}
                pg_restore -e -d restore_check "$base.dump"
                test "$(psql -d restore_check -Atc 'select value from restore_probe')" = 42
                test "$(psql -d restore_check -Atc 'select version_num from alembic_version')" = "$(psql -Atc 'select version_num from alembic_version')"
                dest=$(mktemp -d)
                tar -xzf "$base.tar.gz" -C "$dest"
                test "$(cat "$dest/probe")" = restored
            """)
            run("exec", "-T", "api", "python", "-c",
                "import time; from app.core.rate_limit import get_redis_client; "
                "assert any(get_redis_client().get('monitor:pipeline') or time.sleep(1) for _ in range(65))")
            print("Smoke checks passed including restore and scheduled heartbeat", flush=True)
            if args.load:
                subprocess.run(base + ["run", "--rm", "--no-deps", "-T", "-e", "ISOLATED_LOAD=yes",
                                       "api", "python", "-"], cwd=ROOT, env=env, check=True,
                               text=True, input=(ROOT / "infrastructure/readiness.py").read_text())
        except Exception:
            run("logs", "--tail", "8")
            raise
        finally:
            run("down", "--volumes", "--remove-orphans")


if __name__ == "__main__":
    main()
