"""User accounts, password checks and failed-login lockout."""

from __future__ import annotations

import re
from datetime import timedelta

from sqlalchemy import func, select
from werkzeug.security import check_password_hash, generate_password_hash

from ..extensions import db
from ..models import ROLE_OWNER, ROLES, User, utcnow
from . import audit, settings
from .errors import NotAllowed, ValidationError

USERNAME_RE = re.compile(r"^[a-z0-9_.-]{3,50}$")
MIN_PASSWORD = 8
# Hash used when the username does not exist, so timing does not reveal valid usernames.
_DUMMY_HASH = generate_password_hash("not-a-real-password")


def hash_password(password: str) -> str:
    return generate_password_hash(password)  # Werkzeug default: scrypt


def validate_password(password: str, confirm: str | None = None) -> None:
    if len(password or "") < MIN_PASSWORD:
        raise ValidationError(f"Password must be at least {MIN_PASSWORD} characters.")
    if len(password) > 200:
        raise ValidationError("Password is too long.")
    if confirm is not None and password != confirm:
        raise ValidationError("The two passwords do not match.")


def normalize_username(username: str) -> str:
    name = (username or "").strip().lower()
    if not USERNAME_RE.match(name):
        raise ValidationError(
            "Username must be 3–50 characters: lowercase letters, numbers, dot, dash or underscore."
        )
    return name


def count_users() -> int:
    return db.session.execute(select(func.count(User.id))).scalar_one()


def get_by_username(username: str) -> User | None:
    return db.session.execute(
        select(User).filter_by(username=(username or "").strip().lower())
    ).scalar_one_or_none()


def create_user(username: str, display_name: str, password: str, role: str,
                *, confirm: str | None = None, actor_id: int | None = None) -> User:
    """Create an account. Does not commit."""
    name = normalize_username(username)
    display = (display_name or "").strip()
    if not display:
        raise ValidationError("Enter the person's name.")
    if len(display) > 100:
        raise ValidationError("Name must be at most 100 characters.")
    if role not in ROLES:
        raise ValidationError("Choose a valid role.")
    validate_password(password, confirm)
    if get_by_username(name):
        raise ValidationError(f"The username '{name}' is already taken.")
    user = User(username=name, display_name=display, password_hash=hash_password(password), role=role)
    db.session.add(user)
    db.session.flush()
    audit.record(actor_id or user.id, "user.create", "user", user.id, {"username": name, "role": role})
    return user


class LoginResult:
    def __init__(self, user: User | None = None, error: str | None = None):
        self.user, self.error = user, error


def authenticate(username: str, password: str) -> LoginResult:
    """Check credentials with lockout. Commits the failure/success counters."""
    generic = "Wrong username or password."
    user = get_by_username(username)
    if user is None:
        check_password_hash(_DUMMY_HASH, password or "")
        return LoginResult(error=generic)
    now = utcnow()
    if user.locked_until and user.locked_until > now:
        minutes = max(1, int((user.locked_until - now).total_seconds() // 60) + 1)
        return LoginResult(error=f"Too many failed attempts. Try again in {minutes} minute(s).")
    if not check_password_hash(user.password_hash, password or ""):
        user.failed_login_count += 1
        if user.failed_login_count >= settings.get("security.max_failed_logins"):
            user.locked_until = now + timedelta(minutes=settings.get("security.lockout_minutes"))
            user.failed_login_count = 0
            audit.record(user.id, "user.locked", "user", user.id)
        db.session.commit()
        return LoginResult(error=generic)
    if not user.is_active_user:
        return LoginResult(error="This account has been switched off. Ask the owner.")
    user.failed_login_count = 0
    user.locked_until = None
    user.last_login_at = now
    audit.record(user.id, "user.login", "user", user.id)
    db.session.commit()
    return LoginResult(user=user)


def change_password(user: User, current: str, new: str, confirm: str) -> None:
    if not check_password_hash(user.password_hash, current or ""):
        raise ValidationError("Current password is wrong.")
    validate_password(new, confirm)
    user.password_hash = hash_password(new)
    audit.record(user.id, "user.password_change", "user", user.id)


def reset_password(target: User, new: str, confirm: str, actor_id: int) -> None:
    validate_password(new, confirm)
    target.password_hash = hash_password(new)
    target.failed_login_count = 0
    target.locked_until = None
    audit.record(actor_id, "user.password_reset", "user", target.id)


def _active_owner_count() -> int:
    return db.session.execute(
        select(func.count(User.id)).filter_by(role=ROLE_OWNER, is_active_user=True)
    ).scalar_one()


def set_active(target: User, active: bool, actor: User) -> None:
    if not active:
        if target.id == actor.id:
            raise NotAllowed("You cannot switch off your own account.")
        if target.is_owner and _active_owner_count() <= 1:
            raise NotAllowed("At least one owner account must stay active.")
    target.is_active_user = active
    audit.record(actor.id, "user.activate" if active else "user.deactivate", "user", target.id)
