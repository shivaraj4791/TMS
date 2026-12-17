from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user
from sqlalchemy import select

from ..extensions import db
from ..models import Customer, CustomerCategory, GarmentType
from ..services import billing, measurements, orders
from ..services import customers as svc
from ..services.database import immediate_transaction
from ..services.errors import ServiceError
from ..services.phones import display_phone
from . import owner_required

bp = Blueprint("customers", __name__, url_prefix="/customers")


def _categories():
    return db.session.execute(select(CustomerCategory).filter_by(is_active=True)
                              .order_by(CustomerCategory.sort_order)).scalars().all()


def get_customer_or_404(customer_id: int) -> Customer:
    customer = db.session.get(Customer, customer_id)
    if customer is None:
        abort(404)
    return customer


@bp.app_template_filter("phone")
def phone_filter(value):
    return display_phone(value) if value else ""


@bp.route("/")
def index():
    q = request.args.get("q", "").strip()
    results = svc.search(q, include_inactive=True) if q else None
    return render_template("customers/index.html", q=q, results=results,
                           recent=None if q else svc.recent())


def _form_page(template, customer=None, form=None, error=None, duplicates=None, status=200):
    return render_template(template, customer=customer, form=form or {}, error=error, duplicates=duplicates,
                           categories=_categories(), next_code=svc.next_code_preview()), status


@bp.route("/new", methods=["GET", "POST"])
def new():
    if request.method == "GET":
        return _form_page("customers/form.html", form={"category_id": svc.default_category_id(),
                                                       "phone": request.args.get("phone", "")})
    form = request.form.to_dict()
    try:
        with immediate_transaction():
            customer = svc.register(form, current_user.id, confirm_duplicate=form.get("confirm_duplicate") == "1")
    except svc.DuplicatePhone as exc:
        return _form_page("customers/form.html", form=form, duplicates=exc.matches, status=409)
    except ServiceError as exc:
        return _form_page("customers/form.html", form=form, error=str(exc), status=400)
    flash(f"Customer {customer.full_name} saved as {customer.customer_code}.", "success")
    return redirect(url_for("customers.profile", customer_id=customer.id))


@bp.route("/<int:customer_id>")
def profile(customer_id):
    customer = get_customer_or_404(customer_id)
    garments = db.session.execute(select(GarmentType).filter_by(is_active=True)
                                  .order_by(GarmentType.sort_order)).scalars().all()
    history = measurements.profile_history(customer.id)
    bills = billing.bills_for_customer(customer.id)
    return render_template("customers/profile.html", customer=customer, garments=garments,
                           latest=measurements.latest_profiles(customer.id),
                           history_counts={p.garment_type_id: sum(1 for h in history
                                                                  if h.garment_type_id == p.garment_type_id)
                                           for p in history},
                           duplicates=svc.find_by_phone(customer.phone_e164, exclude_id=customer.id),
                           by_section=measurements.values_by_section, bills=bills, labels=orders.LABELS,
                           dresses=billing.dresses_text,
                           outstanding=sum(b.balance_paise for b in bills if b.status == 'active'))


@bp.route("/<int:customer_id>/edit", methods=["GET", "POST"])
def edit(customer_id):
    customer = get_customer_or_404(customer_id)
    if request.method == "GET":
        form = {"full_name": customer.full_name, "phone": customer.phone_raw, "alt_phone": customer.alt_phone_raw or "",
                "address": customer.address or "", "category_id": customer.category_id,
                "birthday": customer.birthday.isoformat() if customer.birthday else "", "notes": customer.notes or ""}
        return _form_page("customers/form.html", customer=customer, form=form)
    form = request.form.to_dict()
    try:
        changed = svc.update(customer, form, current_user.id, confirm_duplicate=form.get("confirm_duplicate") == "1")
        db.session.commit()
    except svc.DuplicatePhone as exc:
        db.session.rollback()
        return _form_page("customers/form.html", customer=customer, form=form, duplicates=exc.matches, status=409)
    except ServiceError as exc:
        db.session.rollback()
        return _form_page("customers/form.html", customer=customer, form=form, error=str(exc), status=400)
    flash("Customer details saved." if changed else "No changes to save.", "success" if changed else "info")
    return redirect(url_for("customers.profile", customer_id=customer.id))


@bp.route("/<int:customer_id>/active", methods=["POST"])
@owner_required
def toggle_active(customer_id):
    customer = get_customer_or_404(customer_id)
    svc.set_active(customer, not customer.is_active, current_user.id)
    db.session.commit()
    flash("Customer switched on." if customer.is_active else
          "Customer switched off. Their records are kept and still searchable.", "success")
    return redirect(url_for("customers.profile", customer_id=customer.id))
