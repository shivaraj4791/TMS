from flask import Blueprint, current_app, render_template

from ..services import dashboard as dash

bp = Blueprint("dashboard", __name__)


@bp.route("/")
def index():
    return render_template(
        "dashboard/index.html",
        today=dash.shop_today(current_app.config["SHOP_TIMEZONE"]),
        next_bill=dash.next_bill_number(),
        checklist=dash.setup_checklist(),
        customers=dash.customer_counts(),
        orders=dash.order_counts(),
    )
