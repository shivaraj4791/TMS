"""Customer page opened from the QR on the bill. No login; the unguessable link is the key."""

import json

from flask import (
    Blueprint,
    abort,
    current_app,
    redirect,
    render_template,
    request,
    send_file,
    send_from_directory,
    url_for,
)

from ..services import customer_page, settings
from ..services.errors import ServiceError
from ..services.phones import normalize_phone

bp = Blueprint("public", __name__)


@bp.errorhandler(404)
def not_found(_err):
    return render_template("public/notfound.html"), 404, {"Cache-Control": "no-store"}


NO_CACHE = {"Cache-Control": "no-store", "X-Robots-Tag": "noindex, nofollow", "Referrer-Policy": "no-referrer"}


def _shop():
    s = settings.get_many(["shop.name", "shop.phone_1", "shop.phone_2", "shop.address", "shop.opens",
                           "shop.closes", "shop.weekly_holiday"])
    try:
        e164 = normalize_phone(s["shop.phone_1"] or s["shop.phone_2"])[1]
    except ServiceError:
        e164 = None
    return s, (f"tel:{e164}" if e164 else None), (f"https://wa.me/{e164.lstrip('+')}" if e164 else None)


@bp.route("/s", methods=["GET", "POST"])
def shop():
    """Opened from the QR card on the counter: mobile + bill number → that bill's page."""
    if not settings.get("customer_page.enabled"):
        abort(404)
    s, tel, wa = _shop()
    error, form = None, {"phone": "", "bill_no": ""}
    if request.method == "POST":
        form = {"phone": request.form.get("phone", "")[:30], "bill_no": request.form.get("bill_no", "")[:20]}
        try:
            bill = customer_page.lookup(form["phone"], form["bill_no"], request.remote_addr or "?")
        except ServiceError as exc:
            error = str(exc)
        else:
            return redirect(url_for("public.bill", token=bill.customer_token), code=303)
    code = 429 if isinstance(error, str) and error.startswith("Too many") else (400 if error else 200)
    return render_template("public/shop.html", s=s, tel=tel, wa=wa, error=error, form=form), code, NO_CACHE


@bp.route("/s/app.webmanifest")
def shop_manifest():
    if not settings.get("customer_page.enabled"):
        abort(404)
    return _manifest("/s")


def _bill(token):
    bill = customer_page.find(token)
    if bill is None:
        abort(404)
    return bill


@bp.route("/c/<token>")
def bill(token):
    b = _bill(token)
    s, tel, wa = _shop()
    resp = render_template("public/bill.html", v=customer_page.view(b), s=s, token=token, tel=tel, wa=wa,
                           steps=customer_page.STEPS, text=customer_page.STATUS_TEXT,
                           others=customer_page.other_open_bills(b))
    return resp, 200, NO_CACHE


@bp.route("/c/<token>/app.webmanifest")
def manifest(token):
    _bill(token)
    return _manifest(f"/c/{token}")


def _manifest(start):
    name = settings.get("shop.name")
    data = {"name": name, "short_name": name.split(" ")[0].title(), "start_url": start, "scope": "/", "display": "standalone", "background_color": "#ffffff",
            "theme_color": "#1F7FC1",
            "icons": [{"src": url_for("static", filename="img/badge.svg"), "sizes": "any", "type": "image/svg+xml"},
                      {"src": url_for("static", filename="img/icon-192.png"), "sizes": "192x192", "type": "image/png"},
                      {"src": url_for("static", filename="img/icon-512.png"), "sizes": "512x512", "type": "image/png"}]}
    return json.dumps(data), 200, {"Content-Type": "application/manifest+json", "Cache-Control": "no-store",
                                   "X-Robots-Tag": "noindex"}


@bp.route("/sw.js")
def service_worker():
    resp = send_from_directory(current_app.static_folder, "js/sw.js", mimetype="text/javascript", max_age=0)
    resp.headers["Service-Worker-Allowed"] = "/"
    resp.headers["Cache-Control"] = "no-cache"
    return resp


def _is_android() -> bool:
    return "android" in (request.headers.get("User-Agent") or "").lower()


@bp.route("/get")
def get_app():
    """Shop QR card target. Android + app file saved: download the app. Otherwise: the order page."""
    from ..services import customer_app

    if not settings.get("customer_page.enabled"):
        abort(404)
    if not (_is_android() and customer_app.info()):
        return redirect(url_for("public.shop"), code=303)
    s, tel, wa = _shop()
    return render_template("public/get.html", s=s, tel=tel), 200, NO_CACHE


@bp.route("/app.apk")
def apk():
    from ..services import customer_app

    if not settings.get("customer_page.enabled") or customer_app.info() is None:
        abort(404)
    return send_file(customer_app.apk_path(), mimetype="application/vnd.android.package-archive",
                     as_attachment=True, download_name="markandeya-tailors.apk", max_age=0)
