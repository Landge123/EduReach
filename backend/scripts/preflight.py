"""Validate production secrets before running migrations or serving requests."""
from app.core.config import settings
from app.core.credential_encryption import _get_fernet


def main():
    _get_fernet()
    if settings.APP_ENV != "production" or settings.ALLOW_PUBLIC_REGISTRATION:
        raise SystemExit("Invalid production profile")
    if settings.REPORT_WEBHOOK_TOKEN and len(settings.REPORT_WEBHOOK_TOKEN) < 32:
        raise SystemExit("Webhook token must be at least 32 characters")
    if settings.DB_POOL_SIZE + settings.DB_MAX_OVERFLOW < settings.DELIVERY_THREADS + 1:
        raise SystemExit("Allow one database connection per thread plus the campaign lock")
    print("Production preflight passed")


if __name__ == "__main__":
    main()
