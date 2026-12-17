from flask import Blueprint, abort, flash, jsonify, redirect, render_template, request, url_for
from flask_login import current_user

from ..extensions import db
from ..models import Notification, Order
from ..services import billing, notifications
from ..services import orders as svc
from ..services.errors import ServiceError
from . import safe_next

bp = Blueprint("orders", __name__, url_prefix="/orders")
FILTER_LABELS = [("active", "Active"), ("overdue", "Overdue"), ("ready", "Ready"), ("delivered", "Delivered"),
                 ("all", "All")]


def _note_or_404(note_id: int) -> Notification:
    note = db.session.get(Notification, note_id)
    if note is None:
        abort(404)
    return note


@bp.route("/")
def index():
    key = request.args.get("filter", "active")
    if key not in dict(FILTER_LABELS):
        key = "active"
    return render_template("orders/index.html", orders=svc.list_orders(key), current=key, filters=FILTER_LABELS,
                           labels=svc.LABELS, allowed=svc.ALLOWED, dresses=billing.dresses_text,
                           is_overdue=svc.is_overdue)


@bp.route("/ready")
def ready():
    items = []
    for order in svc.list_orders("ready"):
        items.append((order, notifications.prepare_ready(order, current_user.id)))
    db.session.commit()
    return render_template("orders/ready.html", items=items, dresses=billing.dresses_text,
                           whatsapp_url=notifications.whatsapp_url, tel_url=notifications.tel_url,
                           note_labels=notifications.STATUS_LABELS)


@bp.route("/<int:order_id>/status", methods=["POST"])
def change_status(order_id):
    order = db.session.get(Order, order_id) or abort(404)
    new_status = request.form.get("status", "")
    try:
        svc.change_status(order, new_status, current_user.id)
        db.session.commit()
    except ServiceError as exc:
        db.session.rollback()
        flash(str(exc), "danger")
    else:
        bill = order.bill
        if new_status == "ready":
            note = notifications.prepare_ready(order, current_user.id)
            sent = notifications.auto_sms(note, current_user.id)
            db.session.commit()
            if sent is True:
                flash(f"Bill {bill.bill_no} is ready. SMS sent to the shop phone for sending.", "success")
            elif sent is False:
                flash(f"Bill {bill.bill_no} is ready, but the SMS was not sent: {note.sms_error}", "warning")
            else:
                flash(f"Bill {bill.bill_no} is ready. Call or WhatsApp the customer below.", "success")
            return redirect(url_for("bills.show", bill_id=bill.id) + "#inform")
        msg = f"Bill {bill.bill_no}: {svc.LABELS[new_status]}."
        if new_status == "delivered" and bill.balance_paise > 0:
            msg += " The balance is still unpaid."
        flash(msg, "success")
    return redirect(safe_next(request.form.get("next"), url_for("bills.show", bill_id=order.bill_id)))


@bp.route("/notifications/<int:note_id>/opened/<channel>", methods=["POST"])
def opened(note_id, channel):
    """Called by the page when Call or WhatsApp is tapped; records that it was opened."""
    note = _note_or_404(note_id)
    if channel not in ("whatsapp", "call", "sms"):
        abort(404)
    notifications.record_opened(note, channel, current_user.id)
    db.session.commit()
    return jsonify(status=note.status)


@bp.route("/notifications/<int:note_id>/confirm", methods=["POST"])
def confirm(note_id):
    note = _note_or_404(note_id)
    notifications.confirm_informed(note, current_user.id)
    db.session.commit()
    flash("Marked as informed.", "success")
    return redirect(safe_next(request.form.get("next"), url_for("bills.show", bill_id=note.bill_id)))


@bp.route("/notifications/<int:note_id>/sms", methods=["POST"])
def send_sms(note_id):
    note = _note_or_404(note_id)
    ok = notifications.send_sms(note, current_user.id)
    db.session.commit()
    flash("SMS sent to the shop phone for sending." if ok else f"SMS not sent: {note.sms_error}",
          "success" if ok else "warning")
    return redirect(safe_next(request.form.get("next"), url_for("bills.show", bill_id=note.bill_id)))
