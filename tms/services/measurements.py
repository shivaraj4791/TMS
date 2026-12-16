"""Measurement values, slip templates, versioned customer profiles and immutable snapshots.

Rules (CLAUDE.md, .claude/skills/tailor-business-rules):
- Never invent a value. Empty stays empty.
- Keep the text as written ("36¼") plus a normalized decimal string ("36.25"); never float.
- A circled number inside an entry is kept, with a "circled" marker; it is never turned into a quantity.
- Updating measurements adds a new profile version. Old versions and snapshots never change.
- Shirt-slip values and Pant-slip values are stored with their section and never mixed.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from fractions import Fraction

from sqlalchemy import func, select

from ..extensions import db
from ..models import (
    MEASUREMENT_SECTIONS,
    Customer,
    CustomerMeasurementProfile,
    GarmentType,
    MeasurementSnapshot,
    MeasurementTemplateField,
    ProfileValue,
    SnapshotValue,
)
from . import audit, settings
from .errors import ValidationError

UNICODE_FRACTIONS = {"¼": Fraction(1, 4), "½": Fraction(1, 2), "¾": Fraction(3, 4), "⅛": Fraction(1, 8),
                     "⅜": Fraction(3, 8), "⅝": Fraction(5, 8), "⅞": Fraction(7, 8)}
MAX_VALUE = Fraction(999)
# number part: "36", "36.5", "36¼", "36 1/4", "1/2", "½"; optional circle "(27)"; optional suffix letter "15½c"
_VALUE_RE = re.compile(
    r"^(?P<open>\()?\s*"
    r"(?P<num>(?:\d+(?:\.\d+)?)?\s*(?:[¼½¾⅛⅜⅝⅞]|\d+/\d+)?)"
    r"\s*(?P<close>\))?\s*(?P<suffix>[a-zA-Z])?$"
)


@dataclass(frozen=True)
class ParsedValue:
    value_text: str
    value_decimal: str
    marker: str | None


def parse_value(raw: str) -> ParsedValue | None:
    """Parse one handwritten-style measurement. Returns None for an empty entry."""
    text = (raw or "").strip()
    if not text:
        return None
    m = _VALUE_RE.match(text)
    num = (m.group("num") or "").strip() if m else ""
    if not m or not num or bool(m.group("open")) != bool(m.group("close")):
        raise ValidationError(f"“{text}” is not a measurement. Use numbers like 38, 36¼, 36 1/4, 36.25 or (27).")
    total = Fraction(0)
    whole = re.match(r"^\d+(?:\.\d+)?", num)
    rest = num
    if whole and not re.match(r"^\d+/\d+$", num):
        total += Fraction(Decimal(whole.group(0)))
        rest = num[whole.end():].strip()
        if "." in whole.group(0) and rest:
            raise ValidationError(f"“{text}”: use either a decimal or a fraction, not both.")
    if rest:
        if rest in UNICODE_FRACTIONS:
            total += UNICODE_FRACTIONS[rest]
        else:
            n, d = (int(x) for x in rest.split("/"))
            if d == 0 or n >= d:
                raise ValidationError(f"“{text}”: the fraction must be less than 1, like 1/2 or 3/4.")
            total += Fraction(n, d)
    if total > MAX_VALUE:
        raise ValidationError(f"“{text}” is too large for a measurement.")
    # Only fractions with an exact decimal (halves, quarters, eighths, fifths …) are accepted.
    den = total.denominator
    for p in (2, 5):
        while den % p == 0:
            den //= p
    if den != 1:
        raise ValidationError(f"“{text}”: this fraction has no exact decimal value. Use halves, quarters or eighths.")
    decimal_str = format(Decimal(total.numerator) / Decimal(total.denominator), "f")
    if "." in decimal_str:
        decimal_str = decimal_str.rstrip("0").rstrip(".")
    marker = "circled" if m.group("open") else None
    if m.group("suffix"):
        marker = m.group("suffix").lower() if marker is None else f"circled+{m.group('suffix').lower()}"
    return ParsedValue(value_text=re.sub(r"\s+", " ", text), value_decimal=decimal_str, marker=marker)


def split_sequence(raw: str) -> list[str]:
    """Split a slip line exactly as written: '38-36¼-41½-(27)' or '43, 18½, 24½'.

    Separators: dash, comma, semicolon or new line. Spaces inside '36 1/4' are kept.
    """
    text = (raw or "").strip().strip(",;-")
    if not text:
        return []
    return [part.strip() for part in re.split(r"\s*[-,;\n]\s*", text) if part.strip()]


# ---------- templates ----------

def template_fields(section: str, *, include_inactive: bool = False) -> list[MeasurementTemplateField]:
    if section not in MEASUREMENT_SECTIONS:
        raise ValidationError("Unknown measurement slip.")
    stmt = select(MeasurementTemplateField).filter_by(section=section)
    if not include_inactive:
        stmt = stmt.filter_by(is_active=True)
    return list(db.session.execute(stmt.order_by(MeasurementTemplateField.position)).scalars())


def update_template_field(field_id: int, label: str, label_te: str, is_active: bool, user_id: int):
    field = db.session.get(MeasurementTemplateField, field_id)
    if field is None:
        raise ValidationError("That position no longer exists.")
    label = (label or "").strip() or None
    label_te = (label_te or "").strip() or None
    if label and len(label) > 60 or label_te and len(label_te) > 80:
        raise ValidationError("Name is too long.")
    before = {"label": field.label, "active": field.is_active}
    field.label, field.label_te, field.is_active = label, label_te, is_active
    audit.record(user_id, "measurement_field.update", "measurement_template_field", field.id,
                 {"before": before, "label": label, "active": is_active})
    return field


def add_template_field(section: str, label: str, user_id: int) -> MeasurementTemplateField:
    if section not in MEASUREMENT_SECTIONS:
        raise ValidationError("Unknown measurement slip.")
    position = (db.session.execute(select(func.max(MeasurementTemplateField.position)).filter_by(
        section=section)).scalar() or 0) + 1
    if position > 60:
        raise ValidationError("A slip can have at most 60 positions.")
    field = MeasurementTemplateField(section=section, position=position, field_key=f"{section}_{position}",
                                     label=(label or "").strip() or None)
    db.session.add(field)
    db.session.flush()
    audit.record(user_id, "measurement_field.add", "measurement_template_field", field.id, {"section": section})
    return field


# ---------- reading form input ----------

@dataclass
class EnteredValue:
    section: str
    field: MeasurementTemplateField
    parsed: ParsedValue


def read_values(garment: GarmentType, form: dict) -> list[EnteredValue]:
    """Read per-field inputs named '<field_key>' and optional quick lines 'seq_<section>'.

    A quick line fills positions in order. If both a quick line and a box are given for the
    same position and they disagree, nothing is guessed: the user is asked to fix it.
    """
    entered: list[EnteredValue] = []
    errors: list[str] = []
    for section in garment.slip_section_list:
        fields = template_fields(section)
        tokens = split_sequence(form.get(f"seq_{section}", ""))
        if len(tokens) > len(fields):
            errors.append(f"The {section.capitalize()} line has {len(tokens)} values but the {section.capitalize()} "
                          f"slip has {len(fields)} positions. Add positions in Settings or check the line.")
            continue
        for i, field in enumerate(fields):
            box = (form.get(field.field_key) or "").strip()
            seq = tokens[i] if i < len(tokens) else ""
            try:
                p_box, p_seq = parse_value(box), parse_value(seq)
            except ValidationError as exc:
                errors.append(f"{field.display_label}: {exc}")
                continue
            if p_box and p_seq and (p_box.value_decimal, p_box.marker) != (p_seq.value_decimal, p_seq.marker):
                errors.append(f"{field.display_label}: the box says {p_box.value_text} but the quick line says "
                              f"{p_seq.value_text}. Keep only one.")
                continue
            chosen = p_box or p_seq
            if chosen:
                entered.append(EnteredValue(section, field, chosen))
    if errors:
        raise ValidationError(" ".join(errors))
    return entered


def _clean_record_fields(form: dict) -> dict:
    measured_on = (form.get("measured_on") or "").strip()
    try:
        measured = date.fromisoformat(measured_on) if measured_on else date.today()
    except ValueError:
        raise ValidationError("Measurement date must be a valid date.") from None
    if measured > date.today():
        raise ValidationError("Measurement date cannot be in the future.")
    design = (form.get("design_notes") or "").strip() or None
    notes = (form.get("notes") or "").strip() or None
    if design and len(design) > 2000 or notes and len(notes) > 2000:
        raise ValidationError("Notes are too long.")
    return {"measured_on": measured, "design_notes": design, "notes": notes,
            "unit": settings.get("measurements.unit")}


# ---------- profiles (A) ----------

def latest_profile(customer_id: int, garment_type_id: int) -> CustomerMeasurementProfile | None:
    return db.session.execute(select(CustomerMeasurementProfile).filter_by(
        customer_id=customer_id, garment_type_id=garment_type_id, is_latest=True)).scalar_one_or_none()


def profile_history(customer_id: int, garment_type_id: int | None = None) -> list[CustomerMeasurementProfile]:
    stmt = select(CustomerMeasurementProfile).filter_by(customer_id=customer_id)
    if garment_type_id:
        stmt = stmt.filter_by(garment_type_id=garment_type_id)
    return list(db.session.execute(stmt.order_by(CustomerMeasurementProfile.garment_type_id,
                                                 CustomerMeasurementProfile.version.desc())).scalars())


def latest_profiles(customer_id: int) -> list[CustomerMeasurementProfile]:
    return list(db.session.execute(
        select(CustomerMeasurementProfile).filter_by(customer_id=customer_id, is_latest=True)
        .join(GarmentType).order_by(GarmentType.sort_order)).scalars())


def save_profile(customer: Customer, garment: GarmentType, form: dict, user_id: int,
                 *, source: str = "manual") -> CustomerMeasurementProfile:
    """Save measurements as a NEW version and make it the latest. Never edits an older version."""
    if not customer.is_active:
        raise ValidationError("This customer is switched off. Switch them on before adding measurements.")
    if not garment.is_active:
        raise ValidationError(f"{garment.name} is switched off in Settings.")
    values = read_values(garment, form)
    record = _clean_record_fields(form)
    if not values and not record["design_notes"] and not record["notes"]:
        raise ValidationError("Enter at least one measurement or note.")
    previous = latest_profile(customer.id, garment.id)
    if previous:
        previous.is_latest = False
        db.session.flush()  # free the 'one latest' slot before inserting the new version
    version = (db.session.execute(select(func.max(CustomerMeasurementProfile.version)).filter_by(
        customer_id=customer.id, garment_type_id=garment.id)).scalar() or 0) + 1
    profile = CustomerMeasurementProfile(customer_id=customer.id, garment_type_id=garment.id, version=version,
                                         is_latest=True, source=source, created_by_user_id=user_id, **record)
    db.session.add(profile)
    db.session.flush()
    for v in values:
        db.session.add(ProfileValue(profile_id=profile.id, section=v.section, field_key=v.field.field_key,
                                    position=v.field.position, label=v.field.display_label,
                                    value_text=v.parsed.value_text, value_decimal=v.parsed.value_decimal,
                                    marker=v.parsed.marker))
    db.session.flush()
    audit.record(user_id, "measurement.save", "customer_measurement_profile", profile.id,
                 {"customer_id": customer.id, "garment": garment.name, "version": version, "values": len(values)})
    return profile


def values_by_section(record) -> dict[str, list]:
    out: dict[str, list] = {s: [] for s in MEASUREMENT_SECTIONS}
    for v in record.values:
        out[v.section].append(v)
    return out


def form_prefill(profile: CustomerMeasurementProfile | None) -> dict:
    """Previous measurements offered as a starting point for a new entry (nothing saved)."""
    if profile is None:
        return {}
    data = {v.field_key: v.value_text for v in profile.values}
    data.update({"design_notes": profile.design_notes or "", "notes": profile.notes or ""})
    return data


# ---------- snapshots (B) ----------

def snapshot_from_profile(profile: CustomerMeasurementProfile, user_id: int) -> MeasurementSnapshot:
    """Freeze a copy of a profile for a billed garment. The copy never changes afterwards."""
    snap = MeasurementSnapshot(customer_id=profile.customer_id, garment_type_id=profile.garment_type_id,
                               measured_on=profile.measured_on, unit=profile.unit,
                               design_notes=profile.design_notes, notes=profile.notes,
                               source_profile_id=profile.id, created_by_user_id=user_id)
    db.session.add(snap)
    db.session.flush()
    for v in profile.values:
        db.session.add(SnapshotValue(snapshot_id=snap.id, section=v.section, field_key=v.field_key,
                                     position=v.position, label=v.label, value_text=v.value_text,
                                     value_decimal=v.value_decimal, marker=v.marker))
    db.session.flush()
    db.session.refresh(snap)
    return snap


def snapshot_from_form(customer: Customer, garment: GarmentType, form: dict, user_id: int) -> MeasurementSnapshot:
    """Freeze measurements typed for one bill item (used by New Bill in Phase 3)."""
    values = read_values(garment, form)
    record = _clean_record_fields(form)
    snap = MeasurementSnapshot(customer_id=customer.id, garment_type_id=garment.id, created_by_user_id=user_id,
                               **record)
    db.session.add(snap)
    db.session.flush()
    for v in values:
        db.session.add(SnapshotValue(snapshot_id=snap.id, section=v.section, field_key=v.field.field_key,
                                     position=v.field.position, label=v.field.display_label,
                                     value_text=v.parsed.value_text, value_decimal=v.parsed.value_decimal,
                                     marker=v.parsed.marker))
    db.session.flush()
    db.session.refresh(snap)
    return snap
