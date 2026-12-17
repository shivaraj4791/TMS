from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user

from ..extensions import db
from ..models import ROLES, User
from ..services import lists, numbering, settings, users
from ..services.audit import record
from ..services.errors import ServiceError, ValidationError
from ..services.money import paise_to_input
from . import owner_required

bp = Blueprint("settings", __name__, url_prefix="/settings")


@bp.route("/")
@owner_required
def index():
    return render_template("settings/index.html", groups=settings.GROUPS, lists=lists.LIST_MODELS,
                           seq=numbering.get_sequence(numbering.BILL))


@bp.route("/group/<group>", methods=["GET", "POST"])
@owner_required
def group(group):
    meta = next((g for g in settings.GROUPS if g[0] == group), None)
    if meta is None:
        abort(404)
    defs = settings.defs_for_group(group)
    error = None
    values = settings.get_many([d.key for d in defs])
    if request.method == "POST":
        submitted = {d.key: (request.form.get(d.key) if d.kind != "bool" else (request.form.getlist(d.key) or ["0"])[-1])
                     for d in defs}
        try:
            changed = settings.update_many(submitted, current_user.id)
            db.session.commit()
        except ServiceError as exc:
            db.session.rollback()
            error = str(exc)
            values = {**values, **submitted}
        else:
            flash("Settings saved." if changed else "No changes to save.", "success" if changed else "info")
            return redirect(url_for("settings.group", group=group))
    return render_template("settings/group.html", meta=meta, defs=defs, values=values, error=error), \
        (400 if error else 200)


@bp.route("/bill-number", methods=["GET", "POST"])
@owner_required
def bill_number():
    seq = numbering.get_sequence(numbering.BILL)
    error = None
    if request.method == "POST":
        raw = (request.form.get("next_value") or "").strip()
        try:
            if not raw.isdigit():
                raise ServiceError("Enter the next bill number as digits.")
            old = seq.next_value if seq else None
            numbering.set_start(numbering.BILL, int(raw))
            record(current_user.id, "bill_number.set_start", details={"from": old, "to": int(raw)})
            db.session.commit()
        except ServiceError as exc:
            db.session.rollback()
            error = str(exc)
        else:
            flash(f"The next bill will be number {int(raw)}.", "success")
            return redirect(url_for("settings.bill_number"))
    return render_template("settings/bill_number.html", seq=seq, error=error), (400 if error else 200)


@bp.route("/lists/<list_key>", methods=["GET", "POST"])
@owner_required
def list_page(list_key):
    if list_key not in lists.LIST_MODELS:
        abort(404)
    model, title, help_text = lists.LIST_MODELS[list_key]
    error = None
    if request.method == "POST":
        form = request.form.to_dict()
        form["slip_sections"] = request.form.getlist("slip_sections")
        try:
            if form.get("item_id"):
                lists.update_item(model, int(form["item_id"]), form, current_user.id)
            else:
                lists.add_item(model, form, current_user.id)
            db.session.commit()
        except (ServiceError, ValueError) as exc:
            db.session.rollback()
            error = str(exc)
        else:
            flash("Saved.", "success")
            return redirect(url_for("settings.list_page", list_key=list_key))
    return render_template("settings/list.html", list_key=list_key, title=title, help_text=help_text,
                           items=lists.all_items(model), is_garment=(list_key == "garments"),
                           paise_to_input=paise_to_input, error=error), (400 if error else 200)


@bp.route("/users", methods=["GET", "POST"], endpoint="users")
@owner_required
def users_page():
    error = None
    if request.method == "POST":
        f = request.form
        try:
            action = f.get("action")
            if action == "create":
                users.create_user(f.get("username"), f.get("display_name"), f.get("password"),
                                  f.get("role"), confirm=f.get("confirm"), actor_id=current_user.id)
                msg = "Login created."
            else:
                target = db.session.get(User, int(f.get("user_id", 0)))
                if target is None:
                    raise ServiceError("That login no longer exists.")
                if action == "toggle":
                    users.set_active(target, not target.is_active_user, current_user)
                    msg = "Login switched on." if target.is_active_user else "Login switched off."
                elif action == "reset":
                    users.reset_password(target, f.get("password", ""), f.get("confirm", ""), current_user.id)
                    msg = f"Password reset for {target.username}."
                else:
                    abort(400)
            db.session.commit()
        except ServiceError as exc:
            db.session.rollback()
            error = str(exc)
        else:
            flash(msg, "success")
            return redirect(url_for("settings.users"))
    all_users = db.session.execute(db.select(User).order_by(User.role, User.username)).scalars().all()
    return render_template("settings/users.html", users=all_users, roles=ROLES, error=error), \
        (400 if error else 200)



@bp.route("/measurement-slips", methods=["GET", "POST"])
@owner_required
def measurement_slips():
    from ..services import measurements

    error = None
    if request.method == "POST":
        f = request.form
        try:
            if f.get("action") == "add":
                measurements.add_template_field(f.get("section", ""), f.get("label", ""), current_user.id)
                msg = "Position added."
            else:
                measurements.update_template_field(int(f.get("field_id", 0)), f.get("label", ""),
                                                   f.get("label_te", ""), f.get("is_active") == "1", current_user.id)
                msg = "Saved."
            db.session.commit()
        except (ServiceError, ValueError) as exc:
            db.session.rollback()
            error = str(exc)
        else:
            flash(msg, "success")
            return redirect(url_for("settings.measurement_slips"))
    sections = {s: measurements.template_fields(s, include_inactive=True) for s in ("pant", "shirt")}
    return render_template("settings/measurement_slips.html", sections=sections, error=error), (400 if error else 200)


@bp.route("/backup", methods=["GET", "POST"])
@owner_required
def backup_page():
    from ..services import backup

    error = None
    if request.method == "POST":
        try:
            path = backup.create_backup(current_user.id)
        except ServiceError as exc:
            error = str(exc)
        else:
            flash(f"Backup saved: {path.name}", "success")
            return redirect(url_for("settings.backup_page"))
    return render_template("settings/backup.html", backups=backup.list_backups(), folder=backup.backup_dir(),
                           error=error), (400 if error else 200)


@bp.route("/backup/download/<name>")
@owner_required
def backup_download(name):
    from flask import send_file

    from ..services import backup

    try:
        path = backup.resolve(name)
    except ServiceError:
        abort(404)
    return send_file(path, as_attachment=True, download_name=path.name, mimetype="application/zip")


@bp.route("/backup/restore", methods=["POST"])
@owner_required
def backup_restore():
    from ..services import backup

    name = request.form.get("name", "")
    if request.form.get("confirm", "").strip().upper() != "RESTORE":
        flash("Type RESTORE to confirm. Nothing was changed.", "warning")
        return redirect(url_for("settings.backup_page"))
    try:
        manifest = backup.restore(name, current_user.id)
    except ServiceError as exc:
        db.session.rollback()
        flash(f"Restore stopped, nothing was changed: {exc}", "danger")
        return redirect(url_for("settings.backup_page"))
    counts = manifest["counts"]
    flash(f"Restored {name}: {counts['customers']} customers, {counts['bills']} bills. "
          "A safety backup of the previous data was saved first.", "success")
    return redirect(url_for("settings.backup_page"))


@bp.route("/shop-qr-card")
@owner_required
def shop_qr_card():
    from ..services import customer_page

    url = customer_page.shop_url()
    from ..services import customer_app

    return render_template("settings/shop_qr_card.html", url=url, s=settings.get_many(), has_app=customer_app.info(),
                           qr=customer_page.qr_svg(url, scale=8) if url else None)


@bp.route("/customer-app", methods=["GET", "POST"])
@owner_required
def customer_app():
    from ..services import customer_app as app_svc
    from ..services import customer_page

    if request.method == "POST":
        try:
            if request.form.get("action") == "remove":
                app_svc.remove(current_user.id)
                flash("App file removed. The QR now opens the order page.", "success")
            else:
                f = request.files.get("apk")
                if f is None or not f.filename:
                    raise ValidationError("Choose the app file ending in .apk.")
                app_svc.save_upload(f.read(app_svc.MAX_BYTES + 1), f.filename, current_user.id)
                flash("App file saved. Android phones that scan the shop QR now download it.", "success")
            db.session.commit()
        except ServiceError as exc:
            db.session.rollback()
            flash(str(exc), "danger")
        return redirect(url_for("settings.customer_app"))
    return render_template("settings/customer_app.html", info=app_svc.info(), shop_url=customer_page.shop_url())
