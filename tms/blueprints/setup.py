from datetime import UTC, datetime

from flask import Blueprint, redirect, render_template, request, session, url_for
from flask_login import login_user

from ..services import settings
from ..services import setup as setup_service
from ..services.errors import ServiceError

bp = Blueprint("setup", __name__)

SHOP_KEYS = ["shop.name", "shop.proprietor", "shop.brand", "shop.phone_1", "shop.phone_2", "shop.address"]


@bp.route("/setup", methods=["GET", "POST"])
def wizard():
    if setup_service.is_complete():
        return redirect(url_for("auth.login"))
    error = None
    form = {k: settings.DEF_BY_KEY[k].default for k in SHOP_KEYS}
    if request.method == "POST":
        form = request.form.to_dict()
        try:
            owner = setup_service.run_setup(form)
        except ServiceError as exc:
            error = str(exc)
        else:
            session.clear()
            login_user(owner)
            session["last_seen"] = datetime.now(UTC).timestamp()
            return redirect(url_for("dashboard.index"))
    return render_template("setup/wizard.html", form=form, error=error,
                           defs=[settings.DEF_BY_KEY[k] for k in SHOP_KEYS]), (400 if error else 200)
