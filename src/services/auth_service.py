import re
from typing import Optional
import bcrypt
from sqlalchemy.orm import Session
from src.database.models import User

EMAIL_REGEX = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")


def hash_password(password: str) -> str:
    salt = bcrypt.gensalt(rounds=12)
    return bcrypt.hashpw(password.encode("utf-8"), salt).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except Exception:
        return False


def register_user(
    db: Session,
    full_name: str,
    email: str,
    password: str,
    role: str,
    institution: str = "ExamCraft Institute",
) -> tuple[bool, str, Optional[User]]:
    full_name = full_name.strip()
    email = email.strip().lower()
    role = role.strip().lower()

    if len(full_name) < 2:
        return False, "Full name must be at least 2 characters.", None
    if not EMAIL_REGEX.match(email):
        return False, "Please enter a valid email address.", None
    if len(password) < 6:
        return False, "Password must be at least 6 characters long.", None
    if role not in ("educator", "student"):
        return False, "Invalid user role selected.", None

    existing = db.query(User).filter(User.email == email).first()
    if existing:
        return False, "An account with this email already exists.", None

    user = User(
        full_name=full_name,
        email=email,
        password_hash=hash_password(password),
        role=role,
        institution=institution.strip() or "ExamCraft Institute",
    )
    db.add(user)
    db.flush()
    return True, "Registration successful. Please log in.", user


def authenticate_user(
    db: Session, email: str, password: str
) -> tuple[bool, str, Optional[User]]:
    email = email.strip().lower()
    user = db.query(User).filter(User.email == email).first()
    if not user or not verify_password(password, user.password_hash):
        return False, "Invalid email or password.", None
    return True, "Login successful.", user


def update_user_profile(
    db: Session, user_id: int, full_name: str, institution: str
) -> tuple[bool, str]:
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        return False, "User not found."
    if len(full_name.strip()) < 2:
        return False, "Full name must be at least 2 characters."
    user.full_name = full_name.strip()
    user.institution = institution.strip() or "ExamCraft Institute"
    db.flush()
    return True, "Profile updated successfully."


def change_password(
    db: Session, user_id: int, current_password: str, new_password: str
) -> tuple[bool, str]:
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        return False, "User not found."
    if not verify_password(current_password, user.password_hash):
        return False, "Current password is incorrect."
    if len(new_password) < 6:
        return False, "New password must be at least 6 characters."
    user.password_hash = hash_password(new_password)
    db.flush()
    return True, "Password updated successfully."