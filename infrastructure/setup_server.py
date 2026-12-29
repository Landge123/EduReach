"""Initialize a fresh server once. Existing installations must keep their keys."""
import argparse
import base64
import os
from pathlib import Path
import re
import secrets


def initialize(root, domain):
    labels = domain.split(".")
    if (len(labels) < 2 or len(domain) > 253 or not labels[-1].isalpha()
            or any(not re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?", label)
                   for label in labels)):
        raise ValueError("Use a DNS hostname without scheme or path")
    files = {
        root / ".env": f"DOMAIN={domain.lower()}\nPOSTGRES_PASSWORD={secrets.token_hex(36)}\n",
        root / "backend/.env": (
            f"JWT_SECRET_KEY={secrets.token_hex(48)}\n"
            f"MSG91_CREDENTIALS_ENCRYPTION_KEY={base64.urlsafe_b64encode(secrets.token_bytes(32)).decode()}\n"
            "ALLOW_PUBLIC_REGISTRATION=false\n"
        )
    }
    if any(p.exists() or p.is_symlink() for p in files):
        raise FileExistsError("Existing configuration found. Preserve the original secrets.")
    for p, contents in files.items():
        fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(contents)


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("domain")
    initialize(Path(__file__).resolve().parents[1], args.parse_args().domain)
    print("Created fresh server settings. Store both environment files securely.")
