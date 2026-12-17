"""HTTP layer: parse input, call services, render. No business rules here."""

from functools import wraps

from flask import abort
from flask_login import current_user


def owner_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        if not current_user.is_authenticated or not current_user.is_owner:
            abort(403)
        return view(*args, **kwargs)
    wrapper.owner_only = True  # lets the security tests find every owner-only page
    return wrapper


def safe_next(target: str | None, default: str) -> str:
    """Only allow local relative redirects (prevents open redirects)."""
    if target and target.startswith("/") and not target.startswith("//") and "\\" not in target:
        return target
    return default
