from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user
from sqlalchemy import select

from ..extensions import db
from ..models import CustomerMeasurementProfile, GarmentType
from ..services import customers as customer_svc
from ..services import measurements as svc
from ..services import settings
from ..services.errors import ServiceError
from .customers import get_customer_or_404

bp = Blueprint("measurements", __name__, url_prefix="/measurements")


def _garment_or_404(garment_id: int) -> GarmentType:
    garment = db.session.get(GarmentType, garment_id)
    if garment is None:
        abort(404)
    return garment


def _profile_or_404(profile_id: int) -> CustomerMeasurementProfile:
    profile = db.session.get(CustomerMeasurementProfile, profile_id)
    if profile is None:
        abort(404)
    return profile


@bp.route("/")
def index():
    q = request.args.get("q", "").strip()
    recent = db.session.execute(select(CustomerMeasurementProfile).order_by(
        CustomerMeasurementProfile.id.desc()).limit(20)).scalars().all()
    return render_template("measurements/index.html", q=q,
                           results=customer_svc.search(q) if q else None, recent=recent)


@bp.route("/customer/<int:customer_id>/garment/<int:garment_id>/new", methods=["GET", "POST"])
def new(customer_id, garment_id):
    customer = get_customer_or_404(customer_id)
    garment = _garment_or_404(garment_id)
    previous = svc.latest_profile(customer.id, garment.id)
    error = None
    if request.method == "POST":
        form = request.form.to_dict()
        try:
            profile = svc.save_profile(customer, garment, form, current_user.id)
            db.session.commit()
        except ServiceError as exc:
            db.session.rollback()
            error = str(exc)
        else:
            flash(f"{garment.name} measurements saved (version {profile.version}).", "success")
            return redirect(url_for("customers.profile", customer_id=customer.id))
    else:
        form = svc.form_prefill(previous) if request.args.get("from") == "previous" else {}
    previous_values = {v.field_key: v for v in previous.values} if previous else {}
    return render_template("measurements/form.html", customer=customer, garment=garment, form=form,
                           previous=previous, previous_values=previous_values, error=error,
                           sections={s: svc.template_fields(s) for s in garment.slip_section_list},
                           unit=settings.get("measurements.unit")), (400 if error else 200)


@bp.route("/customer/<int:customer_id>/garment/<int:garment_id>/history")
def history(customer_id, garment_id):
    customer = get_customer_or_404(customer_id)
    garment = _garment_or_404(garment_id)
    return render_template("measurements/history.html", customer=customer, garment=garment,
                           versions=svc.profile_history(customer.id, garment.id), by_section=svc.values_by_section)


@bp.route("/<int:profile_id>/print")
def print_slip(profile_id):
    profile = _profile_or_404(profile_id)
    customer = get_customer_or_404(profile.customer_id)
    return render_template("measurements/print.html", profile=profile, customer=customer,
                           by_section=svc.values_by_section(profile), shop=settings.get_many())
