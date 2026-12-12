from datetime import UTC, datetime

from flask import Blueprint, flash, redirect, render_template, request, session, url_for
from flask_login import current_user, login_required, login_user, logout_user

from ..extensions import db
from ..services import audit, users
from . import safe_next

bp = Blueprint("auth", __name__)


@bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard.index"))
    error = None
    if request.method == "POST":
        result = users.authenticate(request.form.get("username", ""), request.form.get("password", ""))
        if result.user:
            session.clear()  # new session on login
            login_user(result.user)
            session["last_seen"] = datetime.now(UTC).timestamp()
            return redirect(safe_next(request.args.get("next"), url_for("dashboard.index")))
        error = result.error
    return render_template("auth/login.html", error=error), (401 if error else 200)


@bp.route("/logout", methods=["POST"])
@login_required
def logout():
    audit.record(current_user.id, "user.logout", "user", current_user.id)
    db.session.commit()
    logout_user()
    session.clear()
    flash("You have logged out.", "info")
    return redirect(url_for("auth.login"))
