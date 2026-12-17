"""Customer page opened from the QR on the bill. No login; the unguessable link is the key."""

import json

from flask import Blueprint, abort, render_template, url_for

from ..services import customer_page, settings
from ..services.errors import ServiceError
from ..services.phones import normalize_phone

bp = Blueprint("public", __name__)


@bp.errorhandler(404)
def not_found(_err):
    return render_template("public/notfound.html"), 404, {"Cache-Control": "no-store"}


def _bill(token):
    bill = customer_page.find(token)
    if bill is None:
        abort(404)
    return bill


@bp.route("/c/<token>")
def bill(token):
    b = _bill(token)
    s = settings.get_many(["shop.name", "shop.phone_1", "shop.phone_2", "shop.address", "shop.opens",
                           "shop.closes", "shop.weekly_holiday"])
    try:
        e164 = normalize_phone(s["shop.phone_1"] or s["shop.phone_2"])[1]
    except ServiceError:
        e164 = None
    resp = render_template("public/bill.html", v=customer_page.view(b), s=s, token=token,
                           tel=f"tel:{e164}" if e164 else None,
                           wa=f"https://wa.me/{e164.lstrip('+')}" if e164 else None,
                           steps=customer_page.STEPS, text=customer_page.STATUS_TEXT)
    return resp, 200, {"Cache-Control": "no-store", "X-Robots-Tag": "noindex, nofollow",
                       "Referrer-Policy": "no-referrer"}


@bp.route("/c/<token>/app.webmanifest")
def manifest(token):
    _bill(token)
    name = settings.get("shop.name")
    data = {"name": name, "short_name": name.split(" ")[0].title(), "start_url": f"/c/{token}",
            "scope": f"/c/{token}", "display": "standalone", "background_color": "#ffffff",
            "theme_color": "#1F7FC1",
            "icons": [{"src": url_for("static", filename="img/badge.svg"), "sizes": "any", "type": "image/svg+xml"},
                      {"src": url_for("static", filename="img/icon-192.png"), "sizes": "192x192", "type": "image/png"},
                      {"src": url_for("static", filename="img/icon-512.png"), "sizes": "512x512", "type": "image/png"}]}
    return json.dumps(data), 200, {"Content-Type": "application/manifest+json", "Cache-Control": "no-store",
                                   "X-Robots-Tag": "noindex"}
