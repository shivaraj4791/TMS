from datetime import date

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user

from ..extensions import db
from ..models import Bill
from ..services import billing as svc
from ..services import notifications, orders
from ..services.database import immediate_transaction
from ..services.errors import ServiceError
from ..services.money import _indian_group, paise_to_input
from . import owner_required

bp = Blueprint("bills", __name__, url_prefix="/bills")


def bill_or_404(bill_id: int) -> Bill:
    bill = db.session.get(Bill, bill_id)
    if bill is None:
        abort(404)
    return bill


def _new_page(form, error=None, choices=None, status=200):
    from ..services import dashboard
    return render_template("bills/new.html", form=form, error=error, choices=choices,
                           garments=svc.active_garments(), occasions=svc.active_occasions(),
                           methods=svc.active_methods(), next_bill=dashboard.next_bill_number(),
                           paise_to_input=paise_to_input), status


@bp.route("/new", methods=["GET", "POST"])
def new():
    if request.method == "GET":
        delivery = svc.default_delivery_date()
        form = {"bill_date": date.today().isoformat(), "number_mode": "auto",
                "expected_delivery_date": delivery.isoformat() if delivery else "",
                "phone": request.args.get("phone", ""), "full_name": request.args.get("name", "")}
        return _new_page(form)
    form = request.form.to_dict()
    try:
        with immediate_transaction():
            bill = svc.create_quick_bill(form, current_user.id)
    except svc.NeedCustomerChoice as exc:
        return _new_page(form, choices=exc.matches, status=409)
    except ServiceError as exc:
        return _new_page(form, error=str(exc), status=400)
    flash(f"Bill {bill.bill_no} saved. The order is in Orders as Received.", "success")
    return redirect(url_for("bills.show", bill_id=bill.id))


@bp.route("/")
def index():
    q = request.args.get("q", "").strip()
    results = svc.search(q) if q else None
    if results and len(results) == 1 and results[0].bill_no.lstrip("0") == q.lstrip("0"):
        return redirect(url_for("bills.show", bill_id=results[0].id))
    recent = None if q else db.session.execute(db.select(Bill).order_by(Bill.id.desc()).limit(20)).scalars().all()
    return render_template("bills/index.html", q=q, results=results, recent=recent, labels=orders.LABELS,
                           dresses=svc.dresses_text)


@bp.route("/<int:bill_id>")
def show(bill_id):
    bill = bill_or_404(bill_id)
    return render_template("bills/show.html", bill=bill, labels=orders.LABELS, allowed=orders.ALLOWED,
                           notes=notifications.for_bill(bill.id), note_labels=notifications.STATUS_LABELS,
                           whatsapp_url=notifications.whatsapp_url, tel_url=notifications.tel_url,
                           methods=svc.active_methods(), dresses=svc.dresses_text,
                           overdue=orders.is_overdue(bill.order), today=date.today().isoformat())


@bp.route("/<int:bill_id>/payment", methods=["POST"])
def add_payment(bill_id):
    bill = bill_or_404(bill_id)
    try:
        svc.add_payment(bill, request.form.to_dict(), current_user.id)
        db.session.commit()
    except ServiceError as exc:
        db.session.rollback()
        flash(str(exc), "danger")
    else:
        flash("Payment recorded.", "success")
    return redirect(url_for("bills.show", bill_id=bill.id) + "#payments")


@bp.route("/<int:bill_id>/payment/<int:payment_id>/reverse", methods=["POST"])
@owner_required
def reverse_payment(bill_id, payment_id):
    bill = bill_or_404(bill_id)
    try:
        svc.reverse_payment(bill, payment_id, request.form.get("reason", ""), current_user.id)
        db.session.commit()
    except ServiceError as exc:
        db.session.rollback()
        flash(str(exc), "danger")
    else:
        flash("Correction recorded. The original payment stays in the history.", "success")
    return redirect(url_for("bills.show", bill_id=bill.id) + "#payments")


@bp.route("/<int:bill_id>/cancel", methods=["POST"])
@owner_required
def cancel(bill_id):
    bill = bill_or_404(bill_id)
    try:
        svc.cancel_bill(bill, request.form.get("reason", ""), current_user.id)
        db.session.commit()
    except ServiceError as exc:
        db.session.rollback()
        flash(str(exc), "danger")
    else:
        flash(f"Bill {bill.bill_no} cancelled. Its number will not be used again.", "success")
    return redirect(url_for("bills.show", bill_id=bill.id))


@bp.route("/<int:bill_id>/print")
def print_bill(bill_id):
    from ..models import GarmentType
    from ..services import settings

    bill = bill_or_404(bill_id)
    printed = db.session.execute(db.select(GarmentType).filter_by(is_system=True)
                                 .order_by(GarmentType.sort_order)).scalars().all()
    printed_ids = {g.id for g in printed}
    by_garment = {i.garment_type_id: i for i in bill.items if i.garment_type_id in printed_ids}

    def t12(hhmm):
        h, m = (int(x) for x in hhmm.split(":"))
        return f"{(h % 12) or 12}.{m:02d} {'AM' if h < 12 else 'PM'}"

    return render_template("bills/print.html", bill=bill, s=settings.get_many(), printed=printed,
                           by_garment=by_garment, extra=[i for i in bill.items if i.garment_type_id not in printed_ids],
                           only_advance=all(p.kind == "advance" for p in bill.payments),
                           rupees=lambda p: ("-" if p < 0 else "") + _indian_group(abs(p) // 100),
                           paise=lambda p: f"{abs(p) % 100:02d}", t12=t12)
