"""Create a user from the terminal. Passwords are typed hidden, never stored in code."""
import getpass
import re
import sys

from sqlalchemy import select

from src.core.security import hash_password
from src.database.database import Base, SessionLocal, engine
from src.models import User, UserRole


def main() -> None:
    Base.metadata.create_all(engine)
    username = input("Username (lowercase letters, numbers, . _ -): ").strip().lower()
    if not re.fullmatch(r"[a-z0-9._-]{3,50}", username):
        sys.exit("That username is not allowed.")
    full_name = input("Full name and job title (for example Chinedu Obi, CISO): ").strip()
    if len(full_name) < 3:
        sys.exit("Please enter a proper name.")
    print("Roles:", ", ".join(role.value for role in UserRole))
    try:
        role = UserRole(input("Role: ").strip().lower())
    except ValueError:
        sys.exit("That role does not exist.")
    password = getpass.getpass("Password (at least 12 characters): ")
    if password != getpass.getpass("Repeat password: "):
        sys.exit("The passwords do not match.")
    if len(password) < 12:
        sys.exit("The password is too short.")

    with SessionLocal() as db:
        if db.scalar(select(User).where(User.username == username)):
            sys.exit("That username already exists.")
        db.add(
            User(
                username=username,
                full_name=full_name,
                role=role,
                password_hash=hash_password(password),
            )
        )
        db.commit()
    print(f"Created {role.value} user: {username}")


if __name__ == "__main__":
    main()
