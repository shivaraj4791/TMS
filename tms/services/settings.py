"""Shop settings: declared here (key, type, default, group), stored in shop_settings.

Every business detail that could change, or that the owner has not confirmed,
is a setting rather than a constant (CLAUDE.md: never hardcode assumptions).
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

from sqlalchemy import select

from ..extensions import db
from ..models import ShopSetting
from . import audit
from .errors import ValidationError

TIME_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday", "none"]


@dataclass(frozen=True)
class SettingDef:
    key: str
    kind: str  # str | text | int | bool | time | choice
    default: object
    group: str
    label: str
    help: str = ""
    choices: tuple[tuple[str, str], ...] = ()
    min_value: int | None = None
    max_value: int | None = None
    max_length: int = 300
    required: bool = False
    owner_only_after_setup: bool = False
    extra: dict = field(default_factory=dict)


GROUPS: list[tuple[str, str, str]] = [
    ("shop", "Shop details", "Name, phones, address and timings printed on bills."),
    ("bill", "Bill and numbering", "Bill numbers and the printed bill's wording."),
    ("customers", "Customers", "Customer ID format."),
    ("measurements", "Measurements", "Units and how slip markings are handled."),
    ("messages", "Customer messages", "WhatsApp message sent when clothes are ready."),
    ("sms", "Automatic SMS", "Send SMS from your own SIM through an Android phone in the shop."),
    ("security", "Login and security", "Session timeout and failed-login lockout."),
    ("system", "System", "Language, uploads and same-Wi-Fi access."),
]

READY_MESSAGE = ("Namaste {name}, your clothes ({dresses}, bill no. {bill_no}) are ready at {shop}. "
                 "Please collect them. {balance_line}Timings {opens} to {closes}.\n"
                 "నమస్తే {name}, మీ బట్టలు (బిల్ నం. {bill_no}) సిద్ధంగా ఉన్నాయి. దయచేసి తీసుకెళ్ళండి.")
READY_SMS = "{shop}: Namaste {name}, your clothes (bill {bill_no}) are ready. {balance_line}Please collect."
TE_TERMS = "నోట్: 30 రోజుల లోపు డెలివరీ తీసుకోనిచో బట్టలకు మా బాధ్యత ఉండదు."

DEFS: list[SettingDef] = [
    # Shop identity — values given by the owner; all editable.
    SettingDef("shop.name", "str", "MARKANDEYA TAILORS", "shop", "Shop name", required=True, max_length=100),
    SettingDef("shop.proprietor", "str", "Markandeya", "shop", "Proprietor", max_length=100),
    SettingDef("shop.brand", "str", "Slimfit", "shop", "Brand", max_length=60),
    SettingDef("shop.phone_1", "str", "7093044897", "shop", "Phone 1", max_length=20),
    SettingDef("shop.phone_2", "str", "7013918953", "shop", "Phone 2", max_length=20),
    SettingDef("shop.address", "text", "#3-16-189/24/A5/1, Akshara Colony, Peddammagadda, Hanamkonda.",
               "shop", "Address", max_length=300),
    SettingDef("shop.opens", "time", "10:00", "shop", "Opens at", help="24-hour time, e.g. 10:00"),
    SettingDef("shop.closes", "time", "20:00", "shop", "Closes at", help="24-hour time, e.g. 20:00"),
    SettingDef("shop.weekly_holiday", "choice", "sunday", "shop", "Weekly holiday",
               choices=tuple((d, d.capitalize() if d != "none" else "No weekly holiday") for d in WEEKDAYS)),
    SettingDef("shop.delivery_time_default", "time", "20:00", "shop", "Delivery time printed on bills",
               help="The paper bill prints “Delivery Date …… 8-00 pm”."),
    # Bill
    SettingDef("bill.number_prefix", "str", "", "bill", "Bill number prefix",
               help="Leave empty to print plain numbers like the paper books.", max_length=10),
    SettingDef("bill.number_min_digits", "int", 5, "bill", "Minimum digits",
               help="Pads with zeros, e.g. 5 digits prints 00042 as 00042.", min_value=1, max_value=9),
    SettingDef("bill.tagline", "str", "We make a latest fashions", "bill", "Tagline on the bill", max_length=120),
    SettingDef("bill.terms_te", "text", TE_TERMS, "bill", "Note on the bill (Telugu)", max_length=300),
    SettingDef("bill.terms_en", "text", "", "bill", "Note on the bill (English)",
               help="Optional. Leave empty to print only the Telugu note.", max_length=300),
    SettingDef("bill.uncollected_days", "int", 30, "bill", "Days before uncollected clothes are flagged",
               help="Used only to highlight orders; nothing happens automatically.", min_value=0, max_value=3650),
    # Customers
    SettingDef("customers.code_prefix", "str", "C", "customers", "Customer ID prefix",
               help="Customer IDs look like C00001. Changing it affects new customers only.", max_length=5),
    # Measurements (labels for Pant 1 / Shirt 1 … are configured with the templates in Phase 2)
    SettingDef("measurements.unit", "choice", "inch", "measurements", "Measurement unit",
               choices=(("inch", "Inches"), ("cm", "Centimetres"))),
    SettingDef("measurements.circled_beside_garment", "choice", "suggest_quantity", "measurements",
               "Circled number beside a garment name (e.g. Lalachi ①)",
               choices=(("suggest_quantity", "Suggest it as the quantity (I confirm)"),
                        ("keep_as_note", "Keep it as a note only"))),
    SettingDef("measurements.circled_inside_entry", "choice", "keep_marked", "measurements",
               "Circled number inside a measurement entry",
               choices=(("keep_marked", "Keep the value and mark it as circled"),
                        ("keep_as_note", "Keep it as a note only")),
               help="Its meaning is not confirmed yet, so it is never turned into a quantity."),
    # Messages. Placeholders: {name} {bill_no} {dresses} {shop} {balance_line} {opens} {closes}
    SettingDef("messages.ready", "text", READY_MESSAGE, "messages", "Clothes ready message",
               help="Words in curly brackets are filled in for each customer: {name}, {bill_no}, {dresses}, "
                    "{shop}, {balance_line}, {opens}, {closes}.", max_length=1000),
    SettingDef("bill.default_delivery_days", "int", 7, "bill", "Default days until delivery",
               help="New Bill suggests a delivery date this many days ahead. 0 leaves it empty.",
               min_value=0, max_value=365),
    SettingDef("messages.ready_sms", "text", READY_SMS, "messages", "Clothes ready SMS",
               help="Sent automatically when SMS is switched on. Keep it short: Telugu letters make SMS longer.",
               max_length=500),
    # Automatic SMS through the free "SMS Gateway for Android" app (local server mode)
    SettingDef("sms.enabled", "bool", False, "sms", "Send SMS automatically when clothes are ready",
               help="Needs an Android phone with your SIM, on the shop Wi-Fi, running SMS Gateway for Android "
                    "with Local Server switched on."),
    SettingDef("sms.gateway_url", "str", "", "sms", "Phone address",
               help="Shown in the phone app, e.g. http://192.168.1.20:8080", max_length=200),
    SettingDef("sms.username", "str", "", "sms", "Phone app username", max_length=100),
    SettingDef("sms.password", "secret", "", "sms", "Phone app password",
               help="Leave empty to keep the saved password.", max_length=200),
    # Security
    SettingDef("security.session_minutes", "int", 480, "security", "Log out after inactivity (minutes)",
               min_value=5, max_value=1440),
    SettingDef("security.max_failed_logins", "int", 5, "security", "Failed logins before lock",
               min_value=3, max_value=20),
    SettingDef("security.lockout_minutes", "int", 15, "security", "Lock duration (minutes)",
               min_value=1, max_value=1440),
    # System
    SettingDef("system.language", "choice", "en", "system", "Language",
               choices=(("en", "English"), ("te", "తెలుగు (Telugu)")),
               help="Telugu screens are completed in Phase 7."),
    SettingDef("system.upload_max_mb", "int", 10, "system", "Largest photo upload (MB)", min_value=1, max_value=25),
    SettingDef("system.lan_mode", "bool", False, "system", "Allow phones on the shop Wi-Fi",
               help="Takes effect when the app is restarted. Only turn on for a trusted, password-protected Wi-Fi."),
]

DEF_BY_KEY = {d.key: d for d in DEFS}


def defs_for_group(group: str) -> list[SettingDef]:
    return [d for d in DEFS if d.group == group]


def get(key: str):
    d = DEF_BY_KEY[key]
    row = db.session.execute(select(ShopSetting).filter_by(key=key)).scalar_one_or_none()
    return d.default if row is None else json.loads(row.value_json)


def get_many(keys: list[str] | None = None) -> dict:
    keys = keys or list(DEF_BY_KEY)
    rows = db.session.execute(select(ShopSetting).where(ShopSetting.key.in_(keys))).scalars()
    stored = {r.key: json.loads(r.value_json) for r in rows}
    return {k: stored.get(k, DEF_BY_KEY[k].default) for k in keys}


def coerce(d: SettingDef, raw):
    """Validate one submitted value (string from a form, or a native value)."""
    if d.kind == "bool":
        return raw in (True, "1", "on", "true", "yes")
    text = "" if raw is None else str(raw).strip()
    if d.kind in ("str", "text", "secret"):
        if d.required and not text:
            raise ValidationError(f"{d.label} is required.")
        if len(text) > d.max_length:
            raise ValidationError(f"{d.label} must be at most {d.max_length} characters.")
        return text
    if d.kind == "int":
        if not re.fullmatch(r"\d+", text):
            raise ValidationError(f"{d.label} must be a whole number.")
        value = int(text)
        if d.min_value is not None and value < d.min_value:
            raise ValidationError(f"{d.label} must be at least {d.min_value}.")
        if d.max_value is not None and value > d.max_value:
            raise ValidationError(f"{d.label} must be at most {d.max_value}.")
        return value
    if d.kind == "time":
        if not TIME_RE.match(text):
            raise ValidationError(f"{d.label} must be a time like 10:00 or 20:00.")
        return text
    if d.kind == "choice":
        if text not in {c[0] for c in d.choices}:
            raise ValidationError(f"Choose a valid option for {d.label}.")
        return text
    raise ValueError(f"unknown setting kind {d.kind}")


def update_many(values: dict, user_id: int | None) -> list[str]:
    """Validate all values first, then save. Returns the keys that changed. Does not commit."""
    clean = {}
    values = {k: v for k, v in values.items() if not (DEF_BY_KEY[k].kind == "secret" and not (v or "").strip())}
    for key, raw in values.items():
        clean[key] = coerce(DEF_BY_KEY[key], raw)
    if "shop.opens" in clean or "shop.closes" in clean:
        opens = clean.get("shop.opens", get("shop.opens"))
        closes = clean.get("shop.closes", get("shop.closes"))
        if opens >= closes:
            raise ValidationError("Closing time must be after opening time.")
    url = clean.get("sms.gateway_url")
    if url and not re.fullmatch(r"https?://[\w.\-]+(:\d{1,5})?/?", url):
        raise ValidationError("Phone address must look like http://192.168.1.20:8080")
    current = get_many(list(clean))
    changed = [k for k, v in clean.items() if current[k] != v]
    for key in changed:
        row = db.session.execute(select(ShopSetting).filter_by(key=key)).scalar_one_or_none()
        payload = json.dumps(clean[key], ensure_ascii=False)
        if row is None:
            db.session.add(ShopSetting(key=key, value_json=payload, updated_by_user_id=user_id))
        else:
            row.value_json = payload
            row.updated_by_user_id = user_id
    if changed:  # never log secret values; keys only
        audit.record(user_id, "settings.update", details={"keys": changed})
    return changed
