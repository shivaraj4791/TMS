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
    from ..models import MeasurementSnapshot
    from ..services import measurements

    bill = bill_or_404(bill_id)
    snapshot_ids = [i.snapshot_id for i in bill.items if i.snapshot_id]
    snapshots = {s.id: s for s in db.session.execute(
        db.select(MeasurementSnapshot).where(MeasurementSnapshot.id.in_(snapshot_ids))).scalars()}
    saved_ids = {i.garment_type_id: bool(measurements.latest_profile(bill.customer_id, i.garment_type_id))
                 for i in bill.items}
    from ..services import customer_page
    link = customer_page.url_for_bill(bill)
    return render_template("bills/show.html", bill=bill, snapshots=snapshots, saved_ids=saved_ids,
                           customer_link=link, customer_qr=customer_page.qr_svg(link) if link else None,
                           by_section=measurements.values_by_section, labels=orders.LABELS, allowed=orders.ALLOWED,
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

    from ..services import customer_page
    link = customer_page.url_for_bill(bill) if bill.status == "active" else None
    return render_template("bills/print.html", bill=bill, s=settings.get_many(), printed=printed,
                           customer_qr=customer_page.qr_svg(link, scale=2) if link else None,
                           by_garment=by_garment, extra=[i for i in bill.items if i.garment_type_id not in printed_ids],
                           only_advance=all(p.kind == "advance" for p in bill.payments),
                           rupees=lambda p: ("-" if p < 0 else "") + _indian_group(abs(p) // 100),
                           paise=lambda p: f"{abs(p) % 100:02d}", t12=t12)


def _item_or_404(bill, item_id):
    from ..models import BillItem
    item = db.session.get(BillItem, item_id)
    if item is None or item.bill_id != bill.id:
        abort(404)
    return item


@bp.route("/<int:bill_id>/dress/<int:item_id>/measurements", methods=["GET", "POST"])
def measure(bill_id, item_id):
    from ..services import measurements, settings

    bill = bill_or_404(bill_id)
    item = _item_or_404(bill, item_id)
    saved = measurements.latest_profile(bill.customer_id, item.garment_type_id)
    error = None
    if request.method == "POST":
        form = request.form.to_dict()
        try:
            svc.measure_item(bill, item, form, current_user.id, update_profile=form.get("update_profile") == "1")
            db.session.commit()
        except ServiceError as exc:
            db.session.rollback()
            error = str(exc)
        else:
            flash(f"{item.garment_type.name} measurements saved on bill {bill.bill_no}.", "success")
            return redirect(url_for("bills.show", bill_id=bill.id) + "#measurements")
    else:
        if item.snapshot_id:
            from ..models import MeasurementSnapshot
            snap = db.session.get(MeasurementSnapshot, item.snapshot_id)
            form = {v.field_key: v.value_text for v in snap.values}
            form.update(design_notes=snap.design_notes or "", notes=snap.notes or "")
        else:
            form = measurements.form_prefill(saved)
        form.setdefault("update_profile", "1")
    return render_template("bills/measure.html", bill=bill, item=item, form=form, saved=saved, error=error,
                           sections={s: measurements.template_fields(s) for s in item.garment_type.slip_section_list},
                           unit=settings.get("measurements.unit")), (400 if error else 200)


@bp.route("/<int:bill_id>/dress/<int:item_id>/use-saved", methods=["POST"])
def use_saved(bill_id, item_id):
    bill = bill_or_404(bill_id)
    item = _item_or_404(bill, item_id)
    try:
        svc.use_saved_measurements(bill, item, current_user.id)
        db.session.commit()
    except ServiceError as exc:
        db.session.rollback()
        flash(str(exc), "danger")
    else:
        flash(f"Saved {item.garment_type.name} measurements copied onto bill {bill.bill_no}.", "success")
    return redirect(url_for("bills.show", bill_id=bill.id) + "#measurements")


@bp.route("/<int:bill_id>/slips")
def print_slips(bill_id):
    from ..models import MeasurementSnapshot
    from ..services import measurements, settings

    bill = bill_or_404(bill_id)
    slips = {"pant": [], "shirt": []}
    for item in bill.items:
        if item.snapshot_id:
            snap = db.session.get(MeasurementSnapshot, item.snapshot_id)
            for section, values in measurements.values_by_section(snap).items():
                if section in item.garment_type.slip_section_list:
                    slips[section].append((item, snap, values))
    return render_template("bills/slips.html", bill=bill, slips=slips, s=settings.get_many())


@bp.route("/<int:bill_id>/customer-link/renew", methods=["POST"])
@owner_required
def renew_customer_link(bill_id):
    bill = bill_or_404(bill_id)
    svc.renew_customer_link(bill, current_user.id)
    db.session.commit()
    flash("New customer link made. The old QR no longer works; print the bill again for the customer.", "success")
    return redirect(url_for("bills.show", bill_id=bill.id) + "#customer-link")
