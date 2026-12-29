"""Build a clean single-server source bundle from an explicit file allowlist."""
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FILES = """
backend/app/**/*.py backend/scripts/*.py backend/migrations/**/*.py
backend/migrations/script.py.mako backend/alembic.ini backend/requirements*.txt
backend/Dockerfile backend/.dockerignore backend/.env.example
frontend/Dockerfile frontend/.dockerignore frontend/Caddyfile frontend/index.html
frontend/public/*.svg frontend/src/**/*.ts frontend/src/**/*.tsx frontend/src/**/*.css
frontend/src/**/*.svg frontend/src/**/*.png frontend/package*.json frontend/vite.config.ts frontend/tsconfig*.json
infrastructure/production.sh infrastructure/backup.sh infrastructure/docker-compose.yml
infrastructure/compose.production.yml infrastructure/setup_server.py infrastructure/smoke.py
infrastructure/readiness.py docs/deployment.md docs/campaign-reliability-audit.md
docs/server-install.md .env.example
""".split()


def build():
    output = ROOT / "dist/edureach-server.tar.gz"
    output.parent.mkdir(exist_ok=True)
    with tarfile.open(output, "w:gz") as bundle:
        for f in sorted({p for pattern in FILES for p in ROOT.glob(pattern)}):
            if not f.is_file() or f.is_symlink() or "backup-" in f.name:
                continue
            info = bundle.gettarinfo(str(f), arcname="edureach/" + f.relative_to(ROOT).as_posix())
            info.uid = info.gid = 0
            info.uname = info.gname = ""
            info.mode = 0o644
            with f.open("rb") as stream:
                bundle.addfile(info, stream)
    print(output)


if __name__ == "__main__":
    build()
