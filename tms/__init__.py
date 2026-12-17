"""MARKANDEYA TAILORS — tailoring management system (Flask app factory)."""

from __future__ import annotations

from datetime import UTC, datetime

from flask import Flask, flash, redirect, render_template, request, session, url_for
from flask_login import current_user, logout_user

from .config import MIGRATIONS_DIR, Config, instance_path, load_or_create_secret_key
from .extensions import babel, csrf, db, login_manager, migrate


def _select_locale():
    try:
        from .services import settings
        return settings.get("system.language")
    except Exception:  # before the database exists
        return "en"


def create_app(config: type[Config] = Config, overrides: dict | None = None) -> Flask:
    inst = instance_path()
    app = Flask(__name__, instance_path=str(inst), instance_relative_config=False)
    app.config.from_object(config)
    app.config["SECRET_KEY"] = load_or_create_secret_key(inst)
    app.config["SQLALCHEMY_DATABASE_URI"] = f"sqlite:///{inst / 'tms.db'}"
    if overrides:
        app.config.update(overrides)

    from .services import database  # noqa: F401  (registers SQLite pragmas)

    db.init_app(app)
    migrate.init_app(app, db, directory=str(MIGRATIONS_DIR), render_as_batch=True)
    csrf.init_app(app)
    babel.init_app(app, locale_selector=_select_locale)
    login_manager.init_app(app)
    login_manager.login_view = "auth.login"
    login_manager.login_message = "Please log in to continue."
    login_manager.session_protection = "strong"

    from . import models

    @login_manager.user_loader
    def load_user(user_id: str):
        return db.session.get(models.User, int(user_id))

    from .blueprints import public

    app.register_blueprint(public.bp)
    if app.config.get("TMS_PUBLIC_ONLY"):
        # Internet-facing copy: ONLY the customer page and static files. No login, settings or staff pages exist here.
        from .services.money import format_inr

        app.jinja_env.filters["inr"] = format_inr
        app.register_error_handler(404, public.not_found)
        app.register_error_handler(405, public.not_found)

        @app.after_request
        def public_headers(resp):
            resp.headers.setdefault("X-Content-Type-Options", "nosniff")
            resp.headers.setdefault("X-Frame-Options", "DENY")
            resp.headers.setdefault("Referrer-Policy", "no-referrer")
            resp.headers.setdefault("Content-Security-Policy",
                                    "default-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'; worker-src 'self'; "
                                    "font-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
            return resp
        return app

    from .blueprints import (
        account,
        auth,
        bills,
        customers,
        dashboard,
        measurements,
        orders,
        reports,
        sections,
        settings_bp,
        setup,
    )
    for bp in (auth.bp, setup.bp, dashboard.bp, sections.bp, settings_bp.bp, account.bp, customers.bp,
               measurements.bp, bills.bp, orders.bp, reports.bp):
        app.register_blueprint(bp)

    _register_hooks(app)
    _register_template_helpers(app)
    _register_errors(app)

    from .cli import register_cli
    register_cli(app)
    return app


def _register_hooks(app: Flask) -> None:
    from .services import settings, setup

    open_endpoints = {"auth.login", "setup.wizard", "static", "public.bill", "public.manifest", "public.shop", "public.shop_manifest", "public.service_worker",
                      "public.get_app", "public.apk"}

    @app.before_request
    def require_setup_and_idle_timeout():
        endpoint = request.endpoint or ""
        if endpoint == "static":
            return None
        if not setup.is_complete():
            if endpoint != "setup.wizard":
                return redirect(url_for("setup.wizard"))
            return None
        if current_user.is_authenticated:
            now = datetime.now(UTC).timestamp()
            last = session.get("last_seen")
            limit = settings.get("security.session_minutes") * 60
            if last and now - last > limit:
                logout_user()
                session.clear()
                flash("You were logged out after a period of inactivity.", "info")
                return redirect(url_for("auth.login", next=request.full_path))
            session["last_seen"] = now
            session.permanent = True
        elif endpoint not in open_endpoints:
            return login_manager.unauthorized()
        return None

    import threading
    backup_lock = threading.Lock()

    @app.before_request
    def daily_backup():
        if not current_user.is_authenticated or app.testing and not app.config.get("TMS_TEST_DAILY_BACKUP"):
            return None
        today = datetime.now(UTC).date()
        if app.config.get("_auto_backup_day") == today:
            return None
        with backup_lock:
            if app.config.get("_auto_backup_day") == today:
                return None
            try:
                if settings.get("backup.daily"):
                    from .services import backup
                    backup.daily_backup_if_due(settings.get("backup.keep_daily"))
            except Exception:  # a failed backup must never stop the shop from working
                app.logger.exception("Automatic daily backup failed")
            finally:
                app.config["_auto_backup_day"] = today  # try again tomorrow or on restart, not every request
        return None

    @app.after_request
    def security_headers(resp):
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("X-Frame-Options", "DENY")
        resp.headers.setdefault("Referrer-Policy", "same-origin")
        resp.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'self'; img-src 'self' data: blob:; style-src 'self'; script-src 'self'; "
            "font-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'",
        )
        if current_user.is_authenticated:
            resp.headers.setdefault("Cache-Control", "no-store")
        return resp


def _register_template_helpers(app: Flask) -> None:
    from .navigation import MOBILE_BAR, NAV
    from .services import money, settings

    app.jinja_env.filters["inr"] = money.format_inr

    def localtime(value, fmt="%d %b %Y, %I:%M %p"):
        """Stored times are UTC; show them in the shop's time zone."""
        from zoneinfo import ZoneInfo
        if value is None:
            return ""
        return value.replace(tzinfo=UTC).astimezone(ZoneInfo(app.config["SHOP_TIMEZONE"])).strftime(fmt)

    app.jinja_env.filters["localtime"] = localtime
    from .services.notifications import sms_url
    app.jinja_env.globals["sms_link"] = sms_url  # visible inside imported macros

    @app.context_processor
    def inject_globals():
        try:
            shop = settings.get_many(["shop.name", "shop.brand", "shop.proprietor"])
        except Exception:
            shop = {"shop.name": "MARKANDEYA TAILORS", "shop.brand": "Slimfit", "shop.proprietor": ""}
        return {"NAV": NAV, "MOBILE_BAR": MOBILE_BAR, "shop": shop}


def _register_errors(app: Flask) -> None:
    for code in (403, 404, 500):
        def handler(err, code=code):
            if code == 500:
                db.session.rollback()
            return render_template(f"errors/{code}.html"), code
        app.register_error_handler(code, handler)

    from flask_wtf.csrf import CSRFError

    @app.errorhandler(CSRFError)
    def csrf_error(err):
        flash("The form expired. Please try again.", "warning")
        return redirect(request.referrer or url_for("dashboard.index"))
