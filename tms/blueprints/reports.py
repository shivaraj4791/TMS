"""Payments list and Reports pages."""

from datetime import datetime
from zoneinfo import ZoneInfo

from flask import Blueprint, current_app, flash, render_template, request

from ..services import reports as svc
from ..services.errors import ServiceError
from . import owner_required

bp = Blueprint("reports", __name__)


def _range():
    today = datetime.now(ZoneInfo(current_app.config["SHOP_TIMEZONE"])).date()
    try:
        return svc.parse_range(request.args.get("start"), request.args.get("end"), today)
    except ServiceError as exc:
        flash(str(exc), "danger")
        return today, today


@bp.route("/payments")
def payments():
    start, end = _range()
    return render_template("reports/payments.html", start=start, end=end, day=svc.payments_between(start, end))


@bp.route("/reports")
@owner_required
def reports():
    start, end = _range()
    return render_template("reports/reports.html", start=start, end=end, s=svc.summary(start, end))
