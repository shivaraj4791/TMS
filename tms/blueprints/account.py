from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user

from ..extensions import db
from ..services import users
from ..services.errors import ServiceError

bp = Blueprint("account", __name__, url_prefix="/account")


@bp.route("/password", methods=["GET", "POST"])
def password():
    error = None
    if request.method == "POST":
        try:
            users.change_password(current_user, request.form.get("current", ""),
                                  request.form.get("new", ""), request.form.get("confirm", ""))
            db.session.commit()
        except ServiceError as exc:
            db.session.rollback()
            error = str(exc)
        else:
            flash("Password changed.", "success")
            return redirect(url_for("dashboard.index"))
    return render_template("account/password.html", error=error), (400 if error else 200)
