"""Bootstrap a new installation without opening public registration."""
from getpass import getpass

from app.core.database import SessionLocal
from app.modules.auth.service import register_user
from app.schemas.auth import UserRegister


def main():
    email = input("Administrator email: ").strip()
    name = input("Full name: ").strip()
    password = getpass("Password (at least 12 characters): ")
    if len(password) < 12 or password != getpass("Confirm password: "):
        raise SystemExit("Password too short or confirmation mismatch.")
    with SessionLocal() as db:
        user = register_user(db, UserRegister(email=email, full_name=name, password=password))
        user.role = "admin"
        db.commit()
    print("Administrator created.")


if __name__ == "__main__":
    main()
