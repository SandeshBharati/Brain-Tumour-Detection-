"""Create an admin account (admins cannot register through the website).

Run from the backend folder:
    ..\\venv\\Scripts\\python create_admin.py
"""

import getpass
import re

from sqlalchemy import or_, select

import security
from audit import log_action
from database import SessionLocal
from db_models import User


def create_admin(username: str, email: str, full_name: str, password: str) -> User:
    email = email.strip().lower()
    if len(password) < 8:
        raise ValueError("Password must be at least 8 characters.")
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise ValueError("Invalid email address.")
    with SessionLocal() as db:
        if db.scalar(select(User).where(or_(User.username == username, User.email == email))):
            raise ValueError("A user with this username or email already exists.")
        user = User(username=username, email=email, full_name=full_name, role="admin",
                    hashed_password=security.hash_password(password))
        db.add(user)
        db.flush()
        log_action(db, None, "create_admin", user.id, "user", user.id)
        db.commit()
        db.refresh(user)
        return user


if __name__ == "__main__":
    username = input("Admin username: ").strip()
    email = input("Admin email: ").strip()
    full_name = input("Full name: ").strip()
    password = getpass.getpass("Password (min 8 characters): ")
    if password != getpass.getpass("Repeat password: "):
        raise SystemExit("Passwords do not match.")
    try:
        admin = create_admin(username, email, full_name, password)
    except ValueError as exc:
        raise SystemExit(f"Error: {exc}")
    print(f"Admin '{admin.username}' created (id {admin.id}).")
